"""The release-images workflow builds each image once per green `main` commit (#264).

It is the build half of the release pipeline (ADR-0036): staging and production deploys
promote these exact images later, so the tag must name the commit CI tested, the images
must be the ones docker-compose.prod.yml pulls, and nothing may move an existing tag.
"""

from pathlib import Path

import yaml

REPO_DIR = Path(__file__).resolve().parents[3]
WORKFLOW = REPO_DIR / ".github" / "workflows" / "release-images.yml"
COMPOSE = REPO_DIR / "docker-compose.prod.yml"
HEAD_SHA = "${{ github.event.workflow_run.head_sha }}"


def load_workflow():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def build_job():
    jobs = load_workflow()["jobs"]
    assert list(jobs) == ["images"]
    return jobs["images"]


def matrix_entries():
    return build_job()["strategy"]["matrix"]["include"]


def step_using(action):
    steps = [step for step in build_job()["steps"] if step.get("uses", "").startswith(action)]
    assert len(steps) == 1, action
    return steps[0]


def compose_image(service):
    image = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"][service]["image"]
    # ${BACKEND_IMAGE:-ghcr.io/...:latest} -> ghcr.io/...
    default = image.split(":-", 1)[1].rstrip("}")
    return default.rsplit(":", 1)[0]


def test_runs_only_after_ci_succeeds_on_a_push_to_main():
    workflow = load_workflow()
    trigger = workflow["on"]

    assert list(trigger) == ["workflow_run"]
    assert trigger["workflow_run"] == {
        "workflows": ["CI"],
        "types": ["completed"],
        "branches": ["main"],
    }
    condition = build_job()["if"]
    assert "github.event.workflow_run.conclusion == 'success'" in condition
    assert "github.event.workflow_run.event == 'push'" in condition
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in condition


def test_only_the_build_job_can_write_packages():
    assert load_workflow()["permissions"] == {"contents": "read"}
    assert build_job()["permissions"] == {"contents": "read", "packages": "write"}


def test_builds_the_images_docker_compose_prod_pulls():
    built = {entry["image"]: entry for entry in matrix_entries()}

    assert set(built) == {"backend", "console"}
    assert f"ghcr.io/daedramex/commerce-platform/{built['backend']['image']}" == compose_image(
        "api"
    )
    assert f"ghcr.io/daedramex/commerce-platform/{built['console']['image']}" == compose_image(
        "console"
    )
    for service in ("worker", "beat", "migrate"):
        assert compose_image(service) == compose_image("api")


def test_build_contexts_match_each_dockerfile():
    built = {entry["image"]: entry for entry in matrix_entries()}

    assert built["backend"]["context"] == "backend"
    assert built["backend"]["dockerfile"] == "backend/Dockerfile"
    # The console builds from the repo root so the pnpm workspace is in the context.
    assert built["console"]["context"] == "."
    assert built["console"]["dockerfile"] == "web/console/Dockerfile"
    for entry in built.values():
        assert (REPO_DIR / entry["dockerfile"]).is_file()


def test_checks_out_and_tags_the_commit_ci_tested():
    checkout = step_using("actions/checkout@")
    assert checkout["with"]["ref"] == HEAD_SHA
    assert checkout["with"]["persist-credentials"] is False

    env = build_job()["env"]
    assert env["IMAGE"] == "ghcr.io/daedramex/commerce-platform/${{ matrix.image }}"
    assert env["TAG"] == f"sha-{HEAD_SHA}"

    build = step_using("docker/build-push-action@")["with"]
    assert build["push"] is True
    assert build["tags"] == "${{ env.IMAGE }}:${{ env.TAG }}"
    assert build["context"] == "${{ matrix.context }}"
    assert build["file"] == "${{ matrix.dockerfile }}"
    assert "org.opencontainers.image.revision=" + HEAD_SHA in build["labels"]
    assert "org.opencontainers.image.source=" in build["labels"]


def test_never_pushes_a_moving_tag():
    content = WORKFLOW.read_text(encoding="utf-8")

    for moving in (":latest", ":staging", ":prod", ":main"):
        assert moving not in content


def test_each_image_carries_its_commit():
    # Deploys move aliases (#264), so the version must live in the image itself.
    built = {entry["image"]: entry for entry in matrix_entries()}
    build = step_using("docker/build-push-action@")["with"]

    assert build["build-args"] == "${{ matrix.build-args }}"
    assert built["backend"]["build-args"] == f"APP_VERSION=sha-{HEAD_SHA}"
    assert built["console"]["build-args"] == f"SENTRY_RELEASE=sha-{HEAD_SHA}"


def test_dockerfiles_turn_the_build_arg_into_a_runtime_variable():
    backend = (REPO_DIR / "backend" / "Dockerfile").read_text(encoding="utf-8")
    console = (REPO_DIR / "web" / "console" / "Dockerfile").read_text(encoding="utf-8")
    console_runner = console.split("AS runner", 1)[1]

    assert "ARG APP_VERSION" in backend and "APP_VERSION=${APP_VERSION}" in backend
    assert "ARG SENTRY_RELEASE" in console_runner
    assert "SENTRY_RELEASE=${SENTRY_RELEASE}" in console_runner


def test_logs_in_to_ghcr_with_the_workflow_token():
    login = step_using("docker/login-action@")["with"]

    assert login["registry"] == "ghcr.io"
    assert login["password"] == "${{ secrets.GITHUB_TOKEN }}"


def test_one_commit_builds_once():
    concurrency = load_workflow()["concurrency"]

    assert concurrency["group"] == f"release-images-{HEAD_SHA}"
    assert concurrency["cancel-in-progress"] is False
