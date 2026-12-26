"""Launch a private local rehearsal. Each judge gets an expiring offline organization."""

import argparse
import os
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]


def verify(port, paths):
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
        assert client.get("/health/ready").is_success
        assert client.get("/docs").status_code == 404
        orgs = set()
        for path in paths:
            client.headers["Authorization"] = "Bearer " + path.read_text().strip()
            profile = client.get("/api/v1/me").raise_for_status().json()
            orgs.add(profile["organization"])
            guide = client.get("/api/v1/demo/guide").raise_for_status().json()
            assert guide["synthetic"] and len(guide["sample_pdfs"]) == 2
            assert client.post("/api/v1/session/rotate").status_code == 403
            url = "/api/v1/agent/conversations"
            client.headers["Idempotency-Key"] = "synthetic-example"
            convo = client.post(url, json={}).raise_for_status().json()
            run = (
                client.post(
                    url + f"/{convo['id']}/messages",
                    json={"text": guide["messages"][1]},
                )
                .raise_for_status()
                .json()
            )
            assert (
                run["metrics"] == []
                and run["response"]["evidence"]["result"]["bill"]["totals"]["landed"]
                == 292375
            )
        assert len(orgs) == len(paths)
        print("Verified isolated offline organizations", len(orgs), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sessions", type=int, choices=range(1, 11), default=2)
    parser.add_argument("--minutes", type=int, choices=range(5, 121), default=45)
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Run the synthetic rehearsal and immediately tear it down",
    )
    args = parser.parse_args()
    project = "procureai-judges-" + secrets.token_hex(5)
    env = dict(
        os.environ,
        RUNTIME_DB_PASSWORD=secrets.token_hex(24),
        RUNTIME_SARVAM_API_KEY="",
        RUNTIME_LIMITS="",
        RUNTIME_CORS_ORIGINS="",
        DEMO_MINUTES=str(args.minutes),
        BACKEND_PORT=str(args.port),
    )

    def compose(*cmd, capture=False):
        return subprocess.run(
            [
                "docker",
                "compose",
                "--env-file",
                os.devnull,
                "-p",
                project,
                "-f",
                "compose.runtime.yaml",
                "-f",
                "compose.judges.yaml",
                *cmd,
            ],
            cwd=ROOT,
            env=env,
            check=True,
            stdout=subprocess.PIPE if capture else None,
            text=True,
        ).stdout

    print("Disposable project", project, flush=True)
    folder = ROOT / "secrets"
    folder.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="judges-", dir=folder) as tmp:
        try:
            compose("up", "--build", "-d", "--wait", "--wait-timeout", "120")
            paths = []
            for i in range(args.sessions):
                line = compose(
                    "exec",
                    "-T",
                    "api",
                    "python",
                    "-m",
                    "procureai.judges",
                    capture=True,
                )
                source = Path(line.split()[-1])
                if source.parent != Path("/app/secrets") or source.suffix != ".token":
                    raise RuntimeError("Unexpected credential path")
                dest = Path(tmp) / f"judge-{i + 1}.token"
                # Docker cp cannot consistently see tmpfs mounts. Capture only
                # into the private launcher directory, never echo the secret.
                value = compose("exec", "-T", "api", "cat", str(source), capture=True)
                with os.fdopen(
                    os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
                ) as f:
                    f.write(value)
                del value
                paths.append(dest)
            if args.verify:
                verify(args.port, paths)
            else:
                print(
                    "Synthetic sessions ready on loopback port",
                    args.port,
                    "private files in",
                    tmp,
                    flush=True,
                )
                time.sleep(args.minutes * 60)
        except KeyboardInterrupt:
            print("Ending rehearsal")
        finally:
            compose("down", "--volumes")


if __name__ == "__main__":
    main()
