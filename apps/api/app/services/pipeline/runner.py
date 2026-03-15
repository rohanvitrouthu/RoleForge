from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.models.models import (
    DocumentChunk,
    Run,
    RunArtifact,
    RunEvent,
    RunEvidence,
    RunPlan,
    RunRequirement,
    RunStatus,
    SourceDocument,
)
from app.core.config import get_settings
from app.prompts.registry import load_prompt
from app.prompts.versions import (
    COVER_LETTER_MARKDOWN_PROMPT_VERSION,
    CUSTOMIZATION_PLAN_PROMPT_VERSION,
    REQUIREMENTS_EXTRACTION_PROMPT_VERSION,
    RESUME_MARKDOWN_PROMPT_VERSION,
)
from app.services.audit.events import EventNormalizer
from app.services.compiler.markdown_pdf import MarkdownPdfRenderer
from app.services.compiler.pdf_packet import merge_pdf_packet
from app.services.diffing.report import build_diff_report
from app.services.llm.contracts import (
    CustomizationPlanPayload,
    RequirementsPayload,
    normalize_customization_plan_payload,
    normalize_requirements_payload,
)
from app.services.llm.provider import get_provider, resolve_llm_config
from app.services.pipeline.state import PipelineState
from app.services.retrieval.keyword import retrieve_evidence_chunks
from app.services.retrieval.semantic import retrieve_semantic_evidence_chunks
from app.services.storage.factory import get_storage_adapter
from app.services.verify.ats import check_ats_roundtrip
from app.services.verify.markdown_structure import validate_cover_letter_markdown, validate_resume_markdown
from app.services.verify.verifier import verify_grounding
from app.utils.text import safe_slug


class PipelineRunner:
    def __init__(self, db: Session):
        self.db = db
        self.storage = get_storage_adapter()
        self.pdf_renderer = MarkdownPdfRenderer()
        self.event_normalizer = EventNormalizer()

    def _emit(
        self,
        run_id: uuid.UUID,
        event_type: str,
        payload: dict[str, Any],
        *,
        category: str = "pipeline",
        node: str | None = None,
        status: str | None = None,
    ) -> None:
        normalized = self.event_normalizer.next_payload(
            str(run_id),
            event_type,
            payload,
            category=category,
            node=node,
            status=status,
        )
        evt = RunEvent(run_id=run_id, event_type=event_type, payload=normalized)
        self.db.add(evt)
        self.db.commit()

    def _retry(self, fn, retries: int = 2, base_delay: float = 0.4):
        attempt = 0
        while True:
            try:
                return fn()
            except Exception:  # noqa: BLE001
                if attempt >= retries:
                    raise
                time.sleep(base_delay * (2**attempt))
                attempt += 1

    def _update_run(self, run_id: uuid.UUID, status: RunStatus, error_message: str | None = None) -> None:
        run = self.db.get(Run, run_id)
        if not run:
            return
        run.status = status
        run.error_message = error_message
        run.updated_at = datetime.now(UTC)
        self.db.commit()

    def _run_folder(self, run: Run) -> str:
        dt = run.created_at
        company_slug = safe_slug(run.company)
        role_slug = safe_slug(run.target_role)
        return f"runs/{dt:%Y}/{dt:%m}/{dt:%d}/{company_slug}__{role_slug}__{run.id}"

    def _base_resume_doc_name(self, base_resume: str) -> str:
        return "base_resume_a" if base_resume == "A" else "base_resume_b"

    def _effective_llm_config(self, state: PipelineState) -> dict[str, Any]:
        return resolve_llm_config(state.get("llm_config")).as_dict()

    def extract_requirements_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        provider = get_provider(state.get("llm_config"))
        prompt = [
            {"role": "system", "content": load_prompt(REQUIREMENTS_EXTRACTION_PROMPT_VERSION)},
            {"role": "user", "content": state["jd_text"]},
        ]

        def _call_and_validate_requirements():
            raw_payload, meta = provider.call_json(
                prompt,
                schema_name="requirements_payload",
                schema=RequirementsPayload.model_json_schema(),
            )
            return normalize_requirements_payload(raw_payload), meta

        payload, meta = self._retry(_call_and_validate_requirements)

        requirements = payload.get("requirements", [])
        run_requirements = []
        for item in requirements:
            rr = RunRequirement(
                run_id=run_id,
                rank=item.get("rank", 0),
                requirement=item.get("requirement", ""),
                proof_criteria=item.get("proof_criteria", "Evidence in source PDFs"),
            )
            self.db.add(rr)
            self.db.flush()
            run_requirements.append({"id": str(rr.id), **item})

        self.db.commit()
        self._emit(
            run_id,
            "extract_requirements.completed",
            {
                "count": len(run_requirements),
                "model": meta.model,
                "backend": meta.backend,
                "cost_estimate_usd": meta.cost_estimate_usd,
                "prompt_version": REQUIREMENTS_EXTRACTION_PROMPT_VERSION,
                "config": self._effective_llm_config(state),
            },
            node="extract_requirements",
            status="completed",
        )
        state["requirements"] = run_requirements
        return state

    def retrieve_evidence_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        settings = get_settings()
        retrieval_backend = settings.retrieval_backend.lower().strip()
        allowed_docs = {self._base_resume_doc_name(state["base_resume"]), "portfolio_projects"}
        retrieved: dict[str, list[dict[str, Any]]] = {}

        for req in state.get("requirements", []):
            if retrieval_backend == "semantic":
                chunks = retrieve_semantic_evidence_chunks(
                    self.db,
                    req.get("requirement", ""),
                    top_k=6,
                    allowed_docs=allowed_docs,
                    embedding_dim=settings.embedding_dim,
                    min_similarity=settings.semantic_min_similarity,
                )
            else:
                chunks = retrieve_evidence_chunks(self.db, req.get("requirement", ""), top_k=6, allowed_docs=allowed_docs)
            retrieved[str(req["id"])] = [
                {
                    "document_name": c.document_name,
                    "page_num": c.page_num,
                    "text": c.text,
                    "score": c.score,
                }
                for c in chunks
            ]

        self._emit(
            run_id,
            "retrieve_evidence.completed",
            {"requirements": len(retrieved), "backend": retrieval_backend},
            node="retrieve_evidence",
            status="completed",
        )
        state["retrieved"] = retrieved
        return state

    def map_evidence_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        evidence_map: dict[str, dict[str, Any]] = {}

        for req in state.get("requirements", []):
            req_id = str(req["id"])
            selected_items = state.get("retrieved", {}).get(req_id, [])[:3]
            snippets = [item["text"][:280] for item in selected_items]
            snippet_details = [
                {
                    "text": item["text"][:280],
                    "score": item.get("score", 0),
                    "document_name": item.get("document_name"),
                    "page_num": item.get("page_num"),
                }
                for item in selected_items
            ]
            strength = "strong" if len(snippets) >= 2 else "weak"
            evidence_map[req_id] = {"strength": strength, "snippets": snippets, "snippet_details": snippet_details}

        for req in state.get("requirements", []):
            req_id = str(req["id"])
            self.db.add(
                RunEvidence(
                    run_id=run_id,
                    requirement_id=uuid.UUID(req_id),
                    strength=evidence_map[req_id]["strength"],
                    evidence_snippets=evidence_map[req_id]["snippets"],
                )
            )
        self.db.commit()

        self._emit(run_id, "map_evidence.completed", {"mapped": len(evidence_map)}, node="map_evidence", status="completed")
        state["evidence_map"] = evidence_map
        return state

    def build_customization_plan_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        provider = get_provider(state.get("llm_config"))
        prompt = [
            {"role": "system", "content": load_prompt(CUSTOMIZATION_PLAN_PROMPT_VERSION)},
            {"role": "user", "content": json.dumps({"requirements": state.get("requirements", []), "evidence_map": state.get("evidence_map", {})})},
        ]

        def _call_and_validate_customization_plan():
            raw_payload, meta = provider.call_json(
                prompt,
                schema_name="customization_plan_payload",
                schema=CustomizationPlanPayload.model_json_schema(),
            )
            return normalize_customization_plan_payload(raw_payload), meta

        payload, meta = self._retry(_call_and_validate_customization_plan)

        plan = {
            "focus_requirements": payload.get("focus_requirements", []),
            "summary_changes": payload.get("summary_changes", {}),
            "skills_reorder": payload.get("skills_reorder", []),
            "experience_edits": payload.get("experience_edits", []),
            "projects_selected": payload.get("projects_selected", []),
        }
        self.db.merge(RunPlan(run_id=run_id, **plan))
        self.db.commit()

        self._emit(
            run_id,
            "build_customization_plan.completed",
            {
                "focus_count": len(plan["focus_requirements"]),
                "model": meta.model,
                "backend": meta.backend,
                "cost_estimate_usd": meta.cost_estimate_usd,
                "prompt_version": CUSTOMIZATION_PLAN_PROMPT_VERSION,
                "config": self._effective_llm_config(state),
            },
            node="build_customization_plan",
            status="completed",
        )
        state["customization_plan"] = plan
        return state

    def _get_source_text(self, doc_name: str) -> str:
        rows = (
            self.db.query(DocumentChunk)
            .join(SourceDocument, DocumentChunk.document_id == SourceDocument.id)
            .filter(SourceDocument.name == doc_name)
            .order_by(DocumentChunk.page_num.asc(), DocumentChunk.chunk_index.asc())
            .all()
        )
        return "\n".join(r.text for r in rows)

    def generate_markdown_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        provider = get_provider(state.get("llm_config"))

        base_doc_name = self._base_resume_doc_name(state["base_resume"])
        base_resume_text = self._get_source_text(base_doc_name)
        portfolio_text = self._get_source_text("portfolio_projects")

        resume_prompt = [
            {
                "role": "system",
                "content": load_prompt(RESUME_MARKDOWN_PROMPT_VERSION),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "mode": state["mode"],
                        "base_resume": state["base_resume"],
                        "target_role": state["target_role"],
                        "company": state["company"],
                        "customization_plan": state.get("customization_plan", {}),
                        "evidence_map": state.get("evidence_map", {}),
                        "base_resume_excerpt": base_resume_text[:3000],
                        "portfolio_excerpt": portfolio_text[:3000],
                    }
                ),
            },
        ]

        resume_markdown, meta = self._retry(lambda: provider.call_text(resume_prompt))
        state["resume_markdown"] = resume_markdown
        if state["mode"] == "resume_cover_letter":
            cover_letter_prompt = [
                {"role": "system", "content": load_prompt(COVER_LETTER_MARKDOWN_PROMPT_VERSION)},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "target_role": state["target_role"],
                            "company": state["company"],
                            "customization_plan": state.get("customization_plan", {}),
                            "evidence_map": state.get("evidence_map", {}),
                            "base_resume_excerpt": base_resume_text[:3000],
                            "portfolio_excerpt": portfolio_text[:3000],
                        }
                    ),
                },
            ]
            cover_letter_markdown, _ = self._retry(lambda: provider.call_text(cover_letter_prompt))
            state["cover_letter_markdown"] = cover_letter_markdown

        self._emit(
            run_id,
            "generate_markdown.completed",
            {
                "model": meta.model,
                "backend": meta.backend,
                "prompt_tokens": meta.prompt_tokens,
                "completion_tokens": meta.completion_tokens,
                "cost_estimate_usd": meta.cost_estimate_usd,
                "resume_prompt_version": RESUME_MARKDOWN_PROMPT_VERSION,
                "cover_letter_prompt_version": COVER_LETTER_MARKDOWN_PROMPT_VERSION if state.get("cover_letter_markdown") else None,
                "config": self._effective_llm_config(state),
            },
            node="generate_markdown",
            status="completed",
        )
        return state

    def verify_grounding_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        base_doc_name = self._base_resume_doc_name(state["base_resume"])
        base_resume_text = self._get_source_text(base_doc_name)
        portfolio_text = self._get_source_text("portfolio_projects")

        result = verify_grounding(
            base_resume_text=base_resume_text,
            portfolio_text=portfolio_text,
            draft_text=state.get("resume_markdown", ""),
            customization_plan=state.get("customization_plan", {}),
            evidence_map=state.get("evidence_map", {}),
            target_role=state["target_role"],
            company=state["company"],
        )

        report = {
            "passed": result.passed,
            "gating_decision": result.gating_decision,
            "confidence_score": result.confidence_score,
            "reasons": result.reasons,
            "offending_lines": result.offending_lines,
            "violations": result.violations,
            "evidence_coverage": result.evidence_coverage,
            "changed_bullets": result.changed_bullets,
            "checks_version": "v2",
        }
        state["diff_report"] = build_diff_report(base_resume_text, state.get("resume_markdown", ""), result.changed_bullets)
        state["verifier_report"] = report
        state["status"] = result.gating_decision

        self._emit(run_id, "verify_grounding.completed", report, node="verify_grounding", status="completed")
        return state

    def validate_markdown_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        resume_result = validate_resume_markdown(state.get("resume_markdown", ""))
        cover_letter_result = None
        if state.get("cover_letter_markdown"):
            cover_letter_result = validate_cover_letter_markdown(state["cover_letter_markdown"])

        reasons = list(resume_result.reasons)
        if cover_letter_result:
            reasons.extend(cover_letter_result.reasons)

        report = {
            "passed": not reasons,
            "gating_decision": "pass" if not reasons else "needs_review",
            "reasons": reasons,
            "resume": resume_result.details,
            "cover_letter": cover_letter_result.details if cover_letter_result else None,
            "checks_version": "v1",
        }
        state["markdown_structure_report"] = report
        if reasons:
            state["status"] = "needs_review"
            self._emit(run_id, "validate_markdown.failed", report, node="validate_markdown", status="failed")
        else:
            self._emit(run_id, "validate_markdown.completed", report, node="validate_markdown", status="completed")
        return state

    def compile_pdf_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        if state.get("status") != "pass":
            self._emit(run_id, "compile_pdf.skipped", {"reason": "verifier_failed"}, node="compile_pdf", status="skipped")
            return state

        run = self.db.get(Run, run_id)
        if not run:
            raise ValueError("run not found")

        run_dir = self._run_folder(run)
        resume_md_uri = self.storage.write_text(f"{run_dir}/outputs/resume.md", state.get("resume_markdown", ""))
        rendered = self._retry(lambda: self.pdf_renderer.render(Path(resume_md_uri)))
        pdf_path = rendered.pdf_path
        logs = rendered.logs
        state.setdefault("artifacts", {})["resume_md"] = resume_md_uri
        state.setdefault("artifacts", {})["compile_logs"] = logs

        if pdf_path and pdf_path.exists():
            state.setdefault("artifacts", {})["resume_pdf"] = str(pdf_path)
            packet_pdf_path = pdf_path
            if state.get("cover_letter_markdown"):
                cover_md_uri = self.storage.write_text(f"{run_dir}/outputs/cover_letter.md", state["cover_letter_markdown"])
                cover_rendered = self._retry(lambda: self.pdf_renderer.render(Path(cover_md_uri)))
                state.setdefault("artifacts", {})["cover_letter_md"] = cover_md_uri
                if cover_rendered.pdf_path.exists():
                    state.setdefault("artifacts", {})["cover_letter_pdf"] = str(cover_rendered.pdf_path)
                    state["artifacts"]["compile_logs"] = f"{logs}\n\n{cover_rendered.logs}"
                    packet_pdf_path = self._retry(
                        lambda: merge_pdf_packet(
                            Path(resume_md_uri).parent / "application_packet.pdf",
                            cover_rendered.pdf_path,
                            pdf_path,
                        )
                    )
            state.setdefault("artifacts", {})["application_packet_pdf"] = str(packet_pdf_path)
            self._emit(
                run_id,
                "compile_pdf.completed",
                {
                    "pdf_path": str(pdf_path),
                    "application_packet_pdf": str(packet_pdf_path),
                    "backend": get_settings().pdf_render_backend.lower().strip(),
                },
                node="compile_pdf",
                status="completed",
            )
        else:
            self._emit(run_id, "compile_pdf.failed", {"logs": logs[-1200:]}, node="compile_pdf", status="failed")

        return state

    def ats_check_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        pdf_uri = state.get("artifacts", {}).get("resume_pdf")
        if not pdf_uri:
            self._emit(run_id, "ats_check.skipped", {"reason": "resume_pdf_missing"}, node="ats_check", status="skipped")
            return state

        result = check_ats_roundtrip(Path(pdf_uri), state.get("resume_markdown", ""))
        report = {
            "passed": result.passed,
            "score": result.score,
            "reasons": result.reasons,
            "output_chars": result.output_chars,
            "output_words": result.output_words,
            "keyword_coverage": result.keyword_coverage,
            "matched_keywords": result.matched_keywords,
            "missing_keywords": result.missing_keywords,
            "checks_version": "v1",
        }
        state["ats_report"] = report

        if result.passed:
            self._emit(
                run_id,
                "ats_check.completed",
                {"score": result.score, "keyword_coverage": result.keyword_coverage},
                node="ats_check",
                status="completed",
            )
        else:
            state["status"] = "needs_review"
            self._emit(
                run_id,
                "ats_check.failed",
                {"score": result.score, "reasons": result.reasons},
                node="ats_check",
                status="failed",
            )

        return state

    def persist_artifacts_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        run = self.db.get(Run, run_id)
        if not run:
            raise ValueError("run not found")

        run_dir = self._run_folder(run)

        self.storage.write_text(f"{run_dir}/inputs/jd.txt", state["jd_text"])
        self.storage.write_text(
            f"{run_dir}/inputs/metadata.json",
            json.dumps(
                {
                    "run_id": state["run_id"],
                    "mode": state["mode"],
                    "base_resume": state["base_resume"],
                    "target_role": state["target_role"],
                    "company": state["company"],
                    "llm_config": state.get("llm_config", {}),
                },
                indent=2,
            ),
        )

        resume_md = state.get("artifacts", {}).get("resume_md")
        if not resume_md:
            resume_md = self.storage.write_text(f"{run_dir}/outputs/resume.md", state.get("resume_markdown", ""))
        verifier_uri = self.storage.write_text(f"{run_dir}/outputs/verifier_report.json", json.dumps(state.get("verifier_report", {}), indent=2))
        llm_config_uri = self.storage.write_text(f"{run_dir}/outputs/llm_effective_config.json", json.dumps(self._effective_llm_config(state), indent=2))
        evidence_uri = self.storage.write_text(f"{run_dir}/outputs/evidence_map.json", json.dumps(state.get("evidence_map", {}), indent=2))
        diff_uri = self.storage.write_text(f"{run_dir}/outputs/diff_report.json", json.dumps(state.get("diff_report", {}), indent=2))
        markdown_structure_uri = self.storage.write_text(
            f"{run_dir}/outputs/markdown_structure_report.json",
            json.dumps(state.get("markdown_structure_report", {}), indent=2),
        )
        ats_uri = self.storage.write_text(f"{run_dir}/outputs/ats_report.json", json.dumps(state.get("ats_report", {}), indent=2))

        if state.get("cover_letter_markdown"):
            cover_md = state.get("artifacts", {}).get("cover_letter_md")
            if not cover_md:
                cover_md = self.storage.write_text(f"{run_dir}/outputs/cover_letter.md", state["cover_letter_markdown"])
            self.db.add(
                RunArtifact(run_id=run_id, artifact_type="cover_letter_md", storage_uri=cover_md, content_text=state["cover_letter_markdown"])
            )

        self.db.add(RunArtifact(run_id=run_id, artifact_type="resume_md", storage_uri=resume_md, content_text=state.get("resume_markdown")))
        self.db.add(
            RunArtifact(
                run_id=run_id,
                artifact_type="verifier_report",
                storage_uri=verifier_uri,
                content_text=json.dumps(state.get("verifier_report", {})),
            )
        )
        self.db.add(
            RunArtifact(
                run_id=run_id,
                artifact_type="llm_effective_config",
                storage_uri=llm_config_uri,
                content_text=json.dumps(self._effective_llm_config(state)),
            )
        )
        self.db.add(RunArtifact(run_id=run_id, artifact_type="evidence_map", storage_uri=evidence_uri, content_text=json.dumps(state.get("evidence_map", {}))))
        self.db.add(RunArtifact(run_id=run_id, artifact_type="diff_report", storage_uri=diff_uri, content_text=json.dumps(state.get("diff_report", {}))))
        self.db.add(
            RunArtifact(
                run_id=run_id,
                artifact_type="markdown_structure_report",
                storage_uri=markdown_structure_uri,
                content_text=json.dumps(state.get("markdown_structure_report", {})),
            )
        )
        self.db.add(RunArtifact(run_id=run_id, artifact_type="ats_report", storage_uri=ats_uri, content_text=json.dumps(state.get("ats_report", {}))))

        pdf_uri = state.get("artifacts", {}).get("resume_pdf")
        if pdf_uri:
            self.db.add(RunArtifact(run_id=run_id, artifact_type="resume_pdf", storage_uri=pdf_uri, content_text=None))
        cover_pdf_uri = state.get("artifacts", {}).get("cover_letter_pdf")
        if cover_pdf_uri:
            self.db.add(RunArtifact(run_id=run_id, artifact_type="cover_letter_pdf", storage_uri=cover_pdf_uri, content_text=None))
        packet_pdf_uri = state.get("artifacts", {}).get("application_packet_pdf")
        if packet_pdf_uri:
            self.db.add(RunArtifact(run_id=run_id, artifact_type="application_packet_pdf", storage_uri=packet_pdf_uri, content_text=None))

        compile_logs = state.get("artifacts", {}).get("compile_logs")
        if compile_logs:
            logs_uri = self.storage.write_text(f"{run_dir}/logs/compile.log", compile_logs)
            self.db.add(RunArtifact(run_id=run_id, artifact_type="compile_log", storage_uri=logs_uri, content_text=None))

        self.db.commit()

        events = self.db.query(RunEvent).filter(RunEvent.run_id == run_id).order_by(RunEvent.created_at.asc()).all()
        jsonl = "\n".join(json.dumps({"event_type": e.event_type, "payload": e.payload, "created_at": e.created_at.isoformat()}) for e in events)
        self.storage.write_text(f"{run_dir}/logs/events.jsonl", jsonl)

        if state.get("status") == "needs_review":
            self._update_run(run_id, RunStatus.needs_review)
        else:
            self._update_run(run_id, RunStatus.completed)

        self._emit(run_id, "persist_artifacts.completed", {"run_dir": run_dir}, node="persist_artifacts", status="completed")
        return state

    def emit_events_node(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        self._emit(run_id, "run.finished", {"status": self.db.get(Run, run_id).status.value}, category="run", node="run", status="completed")
        return state

    def build_graph(self):
        graph = StateGraph(PipelineState)
        graph.add_node("extract_requirements", self.extract_requirements_node)
        graph.add_node("retrieve_evidence", self.retrieve_evidence_node)
        graph.add_node("map_evidence", self.map_evidence_node)
        graph.add_node("build_customization_plan", self.build_customization_plan_node)
        graph.add_node("generate_markdown", self.generate_markdown_node)
        graph.add_node("verify_grounding", self.verify_grounding_node)
        graph.add_node("validate_markdown", self.validate_markdown_node)
        graph.add_node("compile_pdf", self.compile_pdf_node)
        graph.add_node("ats_check", self.ats_check_node)
        graph.add_node("persist_artifacts", self.persist_artifacts_node)
        graph.add_node("emit_events", self.emit_events_node)

        graph.add_edge(START, "extract_requirements")
        graph.add_edge("extract_requirements", "retrieve_evidence")
        graph.add_edge("retrieve_evidence", "map_evidence")
        graph.add_edge("map_evidence", "build_customization_plan")
        graph.add_edge("build_customization_plan", "generate_markdown")
        graph.add_edge("generate_markdown", "verify_grounding")
        graph.add_edge("verify_grounding", "validate_markdown")
        graph.add_edge("validate_markdown", "compile_pdf")
        graph.add_edge("compile_pdf", "ats_check")
        graph.add_edge("ats_check", "persist_artifacts")
        graph.add_edge("persist_artifacts", "emit_events")
        graph.add_edge("emit_events", END)

        return graph.compile()

    def run_pipeline(self, state: PipelineState) -> PipelineState:
        run_id = uuid.UUID(state["run_id"])
        self._update_run(run_id, RunStatus.running)
        self._emit(run_id, "run.started", {"run_id": state["run_id"]}, category="run", node="run", status="started")

        graph = self.build_graph()
        try:
            output = graph.invoke(state)
            return output
        except Exception as exc:  # noqa: BLE001
            self._update_run(run_id, RunStatus.failed, str(exc))
            self._emit(run_id, "run.failed", {"error": str(exc)}, category="run", node="run", status="failed")
            raise
