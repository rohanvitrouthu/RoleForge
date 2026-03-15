from pydantic import BaseModel, Field


class SourceIngestItem(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    version: str = Field(min_length=1, max_length=64)
    path: str = Field(min_length=1)


class SourceIngestRequest(BaseModel):
    sources: list[SourceIngestItem]


class SourceIngestResponse(BaseModel):
    ingested: list[str]
