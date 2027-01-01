"""Launch a private, disposable PostgreSQL 17 / PostGIS 3.5 test instance."""
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "postgis/postgis:17-3.5@sha256:01a6a70e41e6c4467c8f55f6063555ed72db2d6662cd0d571040d42eadaeb6f6"


def docker(*args, **kw):
    return subprocess.check_output(["docker", *args], text=True, **kw).strip()


def run():
    password = secrets.token_hex(24)
    container = docker("run", "--rm", "-d", "-p", "127.0.0.1::5432",
                       "-e", "POSTGRES_PASSWORD", "-e", "POSTGRES_DB=mmd_earthquake",
                       IMAGE, env=dict(os.environ, POSTGRES_PASSWORD=password))
    try:
        port = docker("port", container, "5432/tcp").split(":")[-1]
        for _ in range(90):
            try:
                docker("exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
                break
            except subprocess.CalledProcessError:
                time.sleep(1)
        else:
            raise TimeoutError("PostGIS did not start")
        env = dict(os.environ, EQ_DISPOSABLE="yes", DB_HOST="127.0.0.1", DB_PORT=port,
                   DB_NAME="mmd_earthquake", DB_USER="postgres", DB_PASSWORD=password)
        subprocess.run([sys.executable, "tests/integration.py"], cwd=ROOT, env=env, check=True)
    finally:
        docker("stop", container)


if __name__ == "__main__":
    run()
