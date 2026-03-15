#!/usr/bin/env python3

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENV_EXAMPLE = ROOT / ".env.example"
ENV_FILE = ROOT / ".env"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Start the RoleForge desktop stack with Docker Compose.")
    parser.add_argument("--no-open", action="store_true", help="Do not open the browser after startup.")
    parser.add_argument("--foreground", action="store_true", help="Run docker compose attached instead of detached.")
    parser.add_argument(
        "--timeout",
        type=int,
        default=180,
        help="Seconds to wait for the API health check before exiting with an error.",
    )
    return parser.parse_args()


def ensure_env_file() -> None:
    if ENV_FILE.exists():
        return
    if not ENV_EXAMPLE.exists():
        raise SystemExit("Missing .env.example; cannot bootstrap RoleForge.")
    ENV_FILE.write_text(ENV_EXAMPLE.read_text(), encoding="utf-8")
    print("Created .env from .env.example")


def compose_command() -> list[str]:
    docker = shutil.which("docker")
    if docker:
        return [docker, "compose"]

    legacy = shutil.which("docker-compose")
    if legacy:
        return [legacy]

    raise SystemExit("Docker Compose was not found. Install Docker Desktop or docker-compose first.")


def read_env_value(key: str, default: str) -> str:
    if not ENV_FILE.exists():
        return default

    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        current_key, value = stripped.split("=", 1)
        if current_key.strip() == key:
            return value.strip() or default
    return default


def wait_for_health(url: str, timeout: int) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                if response.status == 200:
                    return
        except urllib.error.URLError:
            time.sleep(2)
            continue
        time.sleep(2)
    raise SystemExit(f"RoleForge did not become healthy within {timeout} seconds. Check `docker compose logs`.")


def main() -> int:
    args = parse_args()
    ensure_env_file()

    compose = compose_command()
    command = [*compose, "up", "--build"]
    if not args.foreground:
        command.append("-d")

    try:
        subprocess.run(command, cwd=ROOT, check=True)
    except subprocess.CalledProcessError as exc:
        return exc.returncode

    if args.foreground:
        return 0

    port = read_env_value("ROLEFORGE_HTTP_PORT", "8000")
    base_url = f"http://localhost:{port}"
    wait_for_health(f"{base_url}/health", args.timeout)
    print(f"RoleForge is ready at {base_url}/")
    print(f"API docs: {base_url}/docs")

    if not args.no_open:
        webbrowser.open(f"{base_url}/")

    return 0


if __name__ == "__main__":
    sys.exit(main())
