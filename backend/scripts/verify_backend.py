"""Local Phase 7 acceptance gate. Only uses a newly created synthetic Compose project."""

import os
import secrets
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"


def verify():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(
        os.environ,
        POSTGRES_PORT=str(port),
        POSTGRES_HOST="127.0.0.1",
        POSTGRES_USER="procureai",
        POSTGRES_DB="procureai",
        POSTGRES_PASSWORD=secrets.token_hex(24),
        APP_ENV="test",
        RUN_POSTGRES_TESTS="1",
        AGENT_ENABLED="false",
        DOCUMENT_AI_ENABLED="false",
        LIVE_SYNTHETIC_OWNER="0",
        SARVAM_API_KEY="synthetic-offline",
    )
    project = "procureai-check-" + secrets.token_hex(8)
    compose = [
        "docker",
        "compose",
        "--env-file",
        os.devnull,
        "--project-name",
        project,
        "-f",
        str(ROOT / "compose.yaml"),
    ]

    def run(*cmd, capture=False, db="procureai"):
        return subprocess.run(
            cmd,
            check=True,
            cwd=BACKEND,
            env={**env, "POSTGRES_DB": db},
            stdout=subprocess.PIPE if capture else None,
        ).stdout

    def inside(*cmd, capture=False):
        return run(*compose, "exec", "-T", "db", *cmd, capture=capture)

    def migration(*args, db="procureai"):
        run(sys.executable, "-m", "alembic", *args, db=db)

    def snapshot(db):
        # Stream stable, sorted synthetic rows into a digest inside the container.
        # Shell pipeline failures must fail the check, even if hashing succeeded.
        return inside(
            "bash",
            "-eo",
            "pipefail",
            "-c",
            r"""
        psql -X -Atq -v ON_ERROR_STOP=1 -U procureai -d "$1" <<'SQL' | sha256sum
        SELECT format('SELECT %L, to_jsonb(t) FROM %I t ORDER BY to_jsonb(t)::text',tablename,tablename)
        FROM pg_tables WHERE schemaname='public' ORDER BY tablename
        \gexec
        SELECT sequencename,last_value FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename;
SQL
        """,
            "verify",
            db,
            capture=True,
        )

    try:
        run(*compose, "up", "-d", "--wait", "db")
        migration("upgrade", "head")
        migration("downgrade", "-1")
        run(
            sys.executable,
            "-c",
            "from procureai.config import load_settings; from procureai.database import Database; assert not Database(load_settings()).ready()",
        )
        migration("upgrade", "head")
        migration("check")
        run(sys.executable, "-m", "pytest", "-q", "--tb=short", "--show-capture=no")
        inside(
            "pg_dump",
            "-Fc",
            "-U",
            "procureai",
            "-d",
            "procureai",
            "-f",
            "/tmp/synthetic.dump",
        )
        inside("createdb", "-U", "procureai", "restored")
        inside(
            "pg_restore",
            "--exit-on-error",
            "--single-transaction",
            "-U",
            "procureai",
            "-d",
            "restored",
            "/tmp/synthetic.dump",
        )
        migration("check", db="restored")
        if snapshot("procureai") != snapshot("restored"):
            raise RuntimeError("Restored database differs from test source")
        print("Restore matched public table rows and sequence values", flush=True)
        run(
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/test_database.py",
            "tests/test_integration.py::test_prd_acceptance",
            "--tb=short",
            "--show-capture=no",
            db="restored",
        )
    finally:
        run(*compose, "down", "--volumes")


if __name__ == "__main__":
    verify()
