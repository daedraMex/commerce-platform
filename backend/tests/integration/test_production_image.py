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


def test_image_collects_static_files_at_build_time():
    collectstatic = [command for command in instructions("RUN") if "collectstatic" in command]

    assert collectstatic
    assert all("--noinput" in command for command in collectstatic)


def test_collectstatic_uses_a_throwaway_secret_without_persisting_it():
    collectstatic = [command for command in instructions("RUN") if "collectstatic" in command]

    assert collectstatic
    assert all("SECRET_KEY=" in command for command in collectstatic)
    assert not any("SECRET_KEY" in value for value in instructions("ENV"))


def test_run_instructions_do_not_use_the_chown_flag():
    runs = instructions("RUN")

    assert runs
    assert not any(run.lower().startswith("--chown") for run in runs)


def test_uv_sync_and_collectstatic_run_as_the_app_user():
    lines = DOCKERFILE.read_text(encoding="utf-8").splitlines()
    user_index = next(
        index for index, line in enumerate(lines) if line.upper().startswith("USER APP")
    )

    for index, line in enumerate(lines):
        if not line.upper().startswith("RUN "):
            continue
        if "uv sync" in line or "collectstatic" in line:
            assert index > user_index, line


def test_collectstatic_does_not_sync_the_dev_group_through_uv_run():
    collectstatic = [command for command in instructions("RUN") if "collectstatic" in command]

    assert collectstatic
    assert all("uv run" not in command for command in collectstatic)


def test_uv_sync_installs_only_frozen_production_dependencies():
    sync = [command for command in instructions("RUN") if "uv sync" in command]

    assert sync
    assert all("--frozen" in command and "--no-dev" in command for command in sync)


def test_image_does_not_rewrite_app_with_a_recursive_chown():
    content = DOCKERFILE.read_text(encoding="utf-8")

    assert not re.search(r"\bchown\s+-R\b", content)
    assert re.search(r"\bchown\s+app:app\s+/app\b", content)


def test_image_copies_the_python_project_as_the_app_user():
    copies = instructions("COPY")

    assert any(
        "--chown=app:app" in copy and "pyproject.toml" in copy and "uv.lock" in copy
        for copy in copies
    )
    assert any("--chown=app:app" in copy and copy.endswith(" .") for copy in copies)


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
