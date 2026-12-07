"""The deploy workflow promotes built images by digest and health-gates them (#264).

ADR-0036: staging runs every image built for main; production runs a v* tag on an
already-built commit, the same digest staging ran. Production secrets stay in the
production environment; a failed gate rolls back and alerts.
"""

from pathlib import Path

import yaml

REPO_DIR = Path(__file__).resolve().parents[3]
WORKFLOW = REPO_DIR / ".github" / "workflows" / "deploy.yml"
RELEASE_IMAGES = REPO_DIR / ".github" / "workflows" / "release-images.yml"
PRODUCTION_ON_TAG = "github.event_name == 'push' && 'production' || 'staging'"


def load():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def job():
    jobs = load()["jobs"]
    assert list(jobs) == ["deploy"]
    return jobs["deploy"]


def step(step_id):
    matches = [item for item in job()["steps"] if item.get("id") == step_id]
    assert len(matches) == 1, step_id
    return matches[0]


def test_staging_follows_built_images_and_production_follows_tags():
    trigger = load()["on"]

    assert trigger["workflow_run"] == {
        "workflows": [yaml.safe_load(RELEASE_IMAGES.read_text(encoding="utf-8"))["name"]],
        "types": ["completed"],
        "branches": ["main"],
    }
    assert trigger["push"] == {"tags": ["v*.*.*"]}
    assert "branches" not in trigger["push"], "a branch push must never deploy production"

    condition = job()["if"]
    assert "startsWith(github.ref, 'refs/tags/v')" in condition
    assert "github.event.workflow_run.conclusion == 'success'" in condition
    # "Release images" is itself started by CI's workflow_run, never by a push, so the
    # run that reaches this workflow has event workflow_run on main (staging deploy of
    # bf9289e was skipped when this required 'push').
    assert "github.event.workflow_run.event == 'workflow_run'" in condition
    assert "github.event.workflow_run.event == 'push'" not in condition
    assert "github.event.workflow_run.head_branch == 'main'" in condition
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in condition


def test_release_images_is_only_started_by_ci_on_main():
    # The deploy trusts a successful "Release images" run; that run's own guard is what
    # makes it a green push to main.
    release = yaml.safe_load(RELEASE_IMAGES.read_text(encoding="utf-8"))
    condition = release["jobs"]["images"]["if"]

    assert release["on"] == {
        "workflow_run": {"workflows": ["CI"], "types": ["completed"], "branches": ["main"]}
    }
    assert "github.event.workflow_run.event == 'push'" in condition
    assert "github.event.workflow_run.conclusion == 'success'" in condition


def test_only_a_tag_run_uses_the_production_environment():
    deploy = job()

    assert deploy["environment"] == "${{ " + PRODUCTION_ON_TAG + " }}"
    assert deploy["env"]["TARGET"] == "${{ " + PRODUCTION_ON_TAG + " }}"
    assert deploy["env"]["ALIAS"] == "${{ github.event_name == 'push' && 'prod' || 'staging' }}"
    assert load()["concurrency"] == {
        "group": "deploy-${{ " + PRODUCTION_ON_TAG + " }}",
        "cancel-in-progress": False,
    }


def test_permissions_allow_only_retagging_packages():
    assert load()["permissions"] == {"contents": "read"}
    assert job()["permissions"] == {"contents": "read", "packages": "write"}


def test_the_commit_deployed_is_the_commit_built():
    sha = job()["env"]["SHA"]
    resolve = step("resolve")["run"]

    assert sha == (
        "${{ github.event_name == 'push' && github.sha || github.event.workflow_run.head_sha }}"
    )
    assert '"$REPOSITORY/$app:sha-$SHA"' in resolve
    assert "was never built" in resolve and "exit 1" in resolve


def test_promotion_retags_a_digest_and_never_rebuilds():
    content = WORKFLOW.read_text(encoding="utf-8")
    promote = step("promote")["run"]

    assert "docker/build-push-action" not in content
    assert "docker build " not in content
    for app in ("backend", "console"):
        assert f'imagetools create --tag "$REPOSITORY/{app}:$ALIAS" "$REPOSITORY/{app}@$' in promote


def test_the_vps_is_reached_only_through_the_forced_deploy_command():
    deploy = step("deploy")["run"]

    assert '"deploy@$DEPLOY_HOST"' in deploy
    assert '"deploy sha-${SHA:0:12} run ${GITHUB_RUN_ID}"' in deploy
    assert "StrictHostKeyChecking=yes" in deploy
    content = WORKFLOW.read_text(encoding="utf-8")
    assert "StrictHostKeyChecking=no" not in content
    # The Dokploy API key stays on the VPS (tools/deploy/berlek_deploy.py).
    assert "x-api-key" not in content and "DOKPLOY_API_KEY" not in content


def test_the_health_gate_waits_for_readiness_on_the_deployed_version():
    gate = step("gate")["run"]

    assert "/api/v1/health/ready/" in gate
    assert 'expected="sha-$SHA"' in gate
    assert '[ "$version" = "$expected" ]' in gate
    assert "/sign-in" in gate
    assert "exit 1" in gate


def test_a_failed_deploy_rolls_back_to_the_previous_digests():
    rollback = step("rollback")

    assert "failure()" in rollback["if"]
    assert "steps.promote.outcome == 'success'" in rollback["if"]
    assert "steps.resolve.outputs.backend_previous != ''" in rollback["if"]
    assert '"$REPOSITORY/backend@$BACKEND_PREVIOUS"' in rollback["run"]
    assert '"$REPOSITORY/console@$CONSOLE_PREVIOUS"' in rollback["run"]
    assert "/api/v1/health/ready/" in rollback["run"]


def test_every_outcome_is_reported_to_telegram():
    report = [item for item in job()["steps"] if item.get("name") == "Report to Telegram"]

    assert len(report) == 1
    assert report[0]["if"] == "always()"
    assert report[0]["env"]["TELEGRAM_BOT_TOKEN"] == "${{ secrets.ALERTS_TELEGRAM_BOT_TOKEN }}"
    assert "rolled back" in report[0]["run"]
    assert "--data-urlencode" in report[0]["run"]


def test_secrets_reach_only_the_steps_that_need_them():
    for item in job()["steps"]:
        text = yaml.safe_dump(item)
        if "secrets.DEPLOY_SSH_KEY" in text:
            assert item["name"] == "Prepare SSH to the VPS"
        if "secrets.ALERTS_TELEGRAM_BOT_TOKEN" in text:
            assert item["name"] == "Report to Telegram"
