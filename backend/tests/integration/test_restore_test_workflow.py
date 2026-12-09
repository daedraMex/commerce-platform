"""The weekly restore test proves the newest production backup restores (#262).

docs/deployment.md (Backups): a scheduled GitHub Actions job restores the newest
production dump into a throwaway Postgres of the major version that
docker-compose.prod.yml runs, checks migrations and row counts, and alerts Telegram
on failure. It runs in its own `restore-test` environment, which holds only a
read-only bucket token, the age identity and the alert secrets: never the production
environment, which needs a reviewer and accepts only v* tags.
"""

from pathlib import Path

import yaml

REPO_DIR = Path(__file__).resolve().parents[3]
WORKFLOW = REPO_DIR / ".github" / "workflows" / "restore-test.yml"


def load():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def job():
    jobs = load()["jobs"]
    assert list(jobs) == ["restore"]
    return jobs["restore"]


def step(step_id):
    matches = [item for item in job()["steps"] if item.get("id") == step_id]
    assert len(matches) == 1, step_id
    return matches[0]


def scripts():
    return "\n".join(item.get("run", "") for item in job()["steps"])


def test_runs_weekly_and_by_hand_only():
    trigger = load()["on"]

    assert set(trigger) == {"schedule", "workflow_dispatch"}
    assert len(trigger["schedule"]) == 1
    minute, hour, day, month, weekday = trigger["schedule"][0]["cron"].split()
    assert (day, month) == ("*", "*")
    assert weekday.isdigit(), "once a week"


def test_uses_its_own_environment_with_read_only_permissions():
    assert load()["permissions"] == {"contents": "read"}
    assert job()["environment"] == "restore-test"
    assert "permissions" not in job()


def test_holds_only_the_restore_secrets():
    text = WORKFLOW.read_text(encoding="utf-8")
    secrets = {part.split("}}")[0].strip() for part in text.split("secrets.")[1:]}

    assert secrets == {
        "R2_RESTORE_ACCESS_KEY_ID",
        "R2_RESTORE_SECRET_ACCESS_KEY",
        "BACKUP_AGE_IDENTITY",
        "ALERTS_TELEGRAM_BOT_TOKEN",
        "ALERTS_TELEGRAM_CHAT_ID",
    }


def test_bucket_credentials_reach_only_the_download_step():
    for item in job()["steps"]:
        env = item.get("env") or {}
        holds_bucket_key = any("R2_RESTORE" in str(value) for value in env.values())
        assert holds_bucket_key == (item.get("id") == "fetch"), item.get("name")
    assert "env" not in job() or not any("secrets." in str(v) for v in job()["env"].values())


def test_restores_the_newest_daily_dump_into_the_compose_postgres_version():
    fetch = step("fetch")["run"]
    assert "--prefix daily/" in fetch
    assert "restore_plan.py pick" in fetch

    checkout = step("dumped-commit")
    assert checkout["with"]["ref"] == "${{ steps.fetch.outputs.commit }}"

    postgres = step("postgres")["run"]
    assert "restore_plan.py postgres" in postgres
    assert "docker-compose.prod.yml" in postgres

    restore = step("restore")["run"]
    assert '"postgres:${POSTGRES_MAJOR}"' in restore
    assert "pg_restore" in restore and "--exit-on-error" in restore
    assert "postgres:1" not in scripts(), "the major version is never hardcoded"


def test_the_age_identity_lives_only_in_a_private_file_that_is_removed():
    decrypt = step("decrypt")
    assert decrypt["env"]["AGE_IDENTITY"] == "${{ secrets.BACKUP_AGE_IDENTITY }}"
    run = decrypt["run"]
    assert "umask 077" in run
    assert "rm -f" in run and "identity" in run
    assert "set -x" not in scripts()


def test_checks_migrations_with_the_code_that_wrote_the_dump():
    migrations = step("migrations")
    assert migrations["working-directory"] == "dumped-commit/backend"
    assert "manage.py migrate --check" in migrations["run"]


def test_smoke_checks_row_counts():
    smoke = step("smoke")["run"]
    assert "count(*)" in smoke
    assert "$REQUIRED_TABLES" in smoke
    assert set(job()["env"]["REQUIRED_TABLES"].split()) >= {"django_migrations", "stores_store"}


def test_restore_errors_never_print_row_data():
    # pg_restore's errors can quote the row it could not load; the log keeps only
    # which statement failed.
    restore = step("restore")["run"]
    assert "details withheld" in restore


def test_alerts_telegram_only_when_it_fails():
    alert = step("alert")
    assert alert["if"] == "failure()"
    assert alert["env"]["TELEGRAM_BOT_TOKEN"] == "${{ secrets.ALERTS_TELEGRAM_BOT_TOKEN }}"
    assert alert["env"]["TELEGRAM_CHAT_ID"] == "${{ secrets.ALERTS_TELEGRAM_CHAT_ID }}"
    assert "api.telegram.org" in alert["run"]


def test_cleans_up_the_restored_data_whatever_happens():
    cleanup = step("cleanup")
    assert cleanup["if"] == "always()"
    assert "docker rm -f" in cleanup["run"]
    assert "rm -rf" in cleanup["run"]
