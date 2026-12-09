"""The restore test picks the dump to restore and the Postgres to restore it into (#262).

The script lives outside the backend (tools/restore_test) and runs with the GitHub
runner's system Python, so these tests load it by path. It reads the bucket listing
that `aws s3api list-objects-v2` prints and the production compose file.
"""

import importlib.util
import json
from pathlib import Path

import pytest

REPO_DIR = Path(__file__).resolve().parents[3]
SCRIPT = REPO_DIR / "tools" / "restore_test" / "restore_plan.py"
spec = importlib.util.spec_from_file_location("restore_plan", SCRIPT)
restore_plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restore_plan)

SHA_OLD = "a" * 40
SHA_NEW = "b" * 40


def listing(*keys):
    return {"Contents": [{"Key": key, "Size": 10} for key in keys]}


def pair(prefix, timestamp, version):
    return [
        f"{prefix}/{timestamp}-{version}-database.dump.age",
        f"{prefix}/{timestamp}-{version}-globals.sql.age",
    ]


def test_picks_the_newest_daily_dump_with_its_globals_and_commit():
    keys = pair("daily", "20261207T090000Z", f"sha-{SHA_OLD}") + pair(
        "daily", "20261208T090000Z", f"sha-{SHA_NEW}"
    )

    plan = restore_plan.pick_backup(listing(*keys))

    assert plan == {
        "database_key": f"daily/20261208T090000Z-sha-{SHA_NEW}-database.dump.age",
        "globals_key": f"daily/20261208T090000Z-sha-{SHA_NEW}-globals.sql.age",
        "commit": SHA_NEW,
        "taken_at": "20261208T090000Z",
    }


def test_never_picks_a_predeploy_dump():
    # A predeploy dump is taken by the new image before its migrations run, so its
    # commit's migrations are not applied yet and `migrate --check` would always fail.
    keys = pair("daily", "20261207T090000Z", f"sha-{SHA_OLD}") + pair(
        "predeploy", "20261208T230000Z", f"sha-{SHA_NEW}"
    )

    plan = restore_plan.pick_backup(listing(*keys))

    assert plan["database_key"].startswith("daily/20261207T090000Z")
    assert plan["commit"] == SHA_OLD


def test_a_dump_without_its_globals_file_is_skipped():
    keys = pair("daily", "20261207T090000Z", f"sha-{SHA_OLD}") + [
        f"daily/20261208T090000Z-sha-{SHA_NEW}-database.dump.age"
    ]

    plan = restore_plan.pick_backup(listing(*keys))

    assert plan["commit"] == SHA_OLD


def test_an_empty_bucket_fails_with_a_clear_error():
    with pytest.raises(restore_plan.PlanError, match="No daily backup"):
        restore_plan.pick_backup({})


def test_a_dump_from_an_unreleased_build_cannot_be_checked_against_its_code():
    keys = pair("daily", "20261208T090000Z", "dev")

    with pytest.raises(restore_plan.PlanError, match="commit"):
        restore_plan.pick_backup(listing(*keys))


def test_postgres_major_version_comes_from_the_compose_file(tmp_path):
    compose = tmp_path / "docker-compose.prod.yml"
    compose.write_text(
        "services:\n  postgres:\n    image: postgres:17.2-alpine\n  redis:\n    image: redis:7\n",
        encoding="utf-8",
    )

    assert restore_plan.postgres_major(compose) == "17"


def test_the_real_compose_file_names_a_postgres_major_version():
    assert restore_plan.postgres_major(REPO_DIR / "docker-compose.prod.yml").isdigit()


def test_a_compose_file_without_postgres_fails(tmp_path):
    compose = tmp_path / "docker-compose.prod.yml"
    compose.write_text("services:\n  redis:\n    image: redis:7\n", encoding="utf-8")

    with pytest.raises(restore_plan.PlanError, match="postgres"):
        restore_plan.postgres_major(compose)


def test_command_line_prints_github_outputs(tmp_path, capsys):
    listing_file = tmp_path / "listing.json"
    listing_file.write_text(
        json.dumps(listing(*pair("daily", "20261208T090000Z", f"sha-{SHA_NEW}"))),
        encoding="utf-8",
    )

    assert restore_plan.main(["pick", str(listing_file)]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert f"commit={SHA_NEW}" in lines
    assert f"database_key=daily/20261208T090000Z-sha-{SHA_NEW}-database.dump.age" in lines


def test_command_line_reports_errors_without_a_traceback(tmp_path, capsys):
    listing_file = tmp_path / "listing.json"
    listing_file.write_text("{}", encoding="utf-8")

    assert restore_plan.main(["pick", str(listing_file)]) == 1
    assert "No daily backup" in capsys.readouterr().err
