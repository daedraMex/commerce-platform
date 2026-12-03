import re
from pathlib import Path

import yaml

BACKEND_DIR = Path(__file__).resolve().parents[2]
DOCKERFILE = BACKEND_DIR / "Dockerfile"
DOCKERIGNORE = BACKEND_DIR / ".dockerignore"
COMPOSE_FILE = BACKEND_DIR.parent / "docker-compose.yml"


def instructions(name):
    prefix = f"{name.upper()} "
    return [
        line[len(prefix) :].strip()
        for line in DOCKERFILE.read_text(encoding="utf-8").splitlines()
        if line.upper().startswith(prefix)
    ]


def command_text(service):
    command = service["command"]
    if isinstance(command, str):
        return command
    return " ".join(str(part) for part in command)


def test_image_runs_the_api_with_gunicorn():
    commands = instructions("CMD") + instructions("ENTRYPOINT")

    assert commands
    assert any("gunicorn" in command for command in commands)
    assert any("config.wsgi:application" in command for command in commands)


def test_image_runs_as_a_non_root_user():
    users = instructions("USER")

    assert users
    assert users[-1].split(":", 1)[0] not in {"root", "0"}


def test_image_installs_backup_tooling():
    content = DOCKERFILE.read_text(encoding="utf-8")
    install_line = next(
        line
        for line in content.splitlines()
        if "apt-get install" in line and "postgresql-client" in line
    )

    assert re.search(r"\bage\b", install_line)
    assert "postgresql-client-16" in install_line
    assert "postgresql-client " not in install_line


def test_image_takes_app_version_from_the_environment():
    content = DOCKERFILE.read_text(encoding="utf-8")

    assert re.search(r"^ARG APP_VERSION\b", content, re.MULTILINE)
    assert re.search(r"^ENV APP_VERSION\b", content, re.MULTILINE)


def test_dockerignore_keeps_secrets_and_local_media_out_of_the_image():
    patterns = {
        line.strip()
        for line in DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }

    assert ".env" in patterns
    assert ".env.*" in patterns
    assert "media/" in patterns
    assert "private-media/" in patterns
    assert not any(pattern.startswith("!.env") for pattern in patterns)


def test_image_never_copies_an_env_file():
    assert not any(".env" in source for source in instructions("COPY"))


def test_worker_and_beat_run_from_the_same_backend_image():
    services = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))["services"]
    worker = services["worker"]
    beat = services["beat"]

    assert worker["build"]["context"] == "./backend"
    assert beat["build"]["context"] == worker["build"]["context"]

    worker_command = command_text(worker).split()
    beat_command = command_text(beat).split()
    assert worker_command[:3] == ["celery", "-A", "config"]
    assert "worker" in worker_command
    assert "beat" not in worker_command
    assert beat_command[:3] == ["celery", "-A", "config"]
    assert "beat" in beat_command
    assert "worker" not in beat_command
