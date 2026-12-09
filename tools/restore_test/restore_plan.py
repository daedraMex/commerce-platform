#!/usr/bin/env python3
"""Plan the weekly restore test (#262): which dump to restore and into which Postgres.

Runs on the GitHub runner with its system Python, standard library only.

  restore_plan.py pick <listing.json>      newest daily dump, as GitHub step outputs
  restore_plan.py postgres <compose.yml>   the Postgres major version production runs

The listing is what `aws s3api list-objects-v2 --prefix daily/` prints. Backup keys
are `<prefix>/<UTC timestamp>-<app version>-<file>.age` (backup_database): the app
version is `sha-<commit>`, the image that took the dump, so the restored database is
checked against the code that wrote it.

Only daily dumps are picked. A predeploy dump is taken by the new image before its
migrations run, so `migrate --check` against its commit would always report the
migrations that deploy was about to apply.
"""

import json
import re
import sys

DATABASE_SUFFIX = "-database.dump.age"
GLOBALS_SUFFIX = "-globals.sql.age"
DAILY_KEY = re.compile(
    r"^daily/(?P<taken_at>\d{8}T\d{6}Z)-(?P<version>.+)" + re.escape(DATABASE_SUFFIX) + "$"
)
COMMIT_VERSION = re.compile(r"^sha-(?P<commit>[0-9a-f]{40})$")
POSTGRES_IMAGE = re.compile(
    r"^\s*image:\s*[\"']?(?:[\w.-]+/)*postgres:(?P<major>\d+)", re.MULTILINE
)


class PlanError(Exception):
    pass


def pick_backup(listing):
    keys = {item["Key"] for item in listing.get("Contents") or []}
    candidates = []
    for key in keys:
        match = DAILY_KEY.match(key)
        if not match:
            continue
        globals_key = key[: -len(DATABASE_SUFFIX)] + GLOBALS_SUFFIX
        if globals_key not in keys:
            continue
        candidates.append((match["taken_at"], key, globals_key, match["version"]))
    if not candidates:
        raise PlanError("No daily backup with its globals file was found in the bucket.")

    taken_at, database_key, globals_key, version = max(candidates)
    commit = COMMIT_VERSION.match(version)
    if not commit:
        raise PlanError(
            f"The newest daily backup ({database_key}) was taken by version {version!r}, "
            "not by a released commit, so its schema cannot be checked against its code."
        )
    return {
        "database_key": database_key,
        "globals_key": globals_key,
        "commit": commit["commit"],
        "taken_at": taken_at,
    }


def postgres_major(compose_path):
    with open(compose_path, encoding="utf-8") as compose:
        match = POSTGRES_IMAGE.search(compose.read())
    if not match:
        raise PlanError(f"No postgres:<major> image found in {compose_path}.")
    return match["major"]


def main(argv):
    try:
        if len(argv) == 2 and argv[0] == "pick":
            with open(argv[1], encoding="utf-8") as listing:
                plan = pick_backup(json.load(listing))
            for name, value in plan.items():
                print(f"{name}={value}")
        elif len(argv) == 2 and argv[0] == "postgres":
            print(f"major={postgres_major(argv[1])}")
        else:
            raise PlanError("usage: restore_plan.py pick <listing.json> | postgres <compose.yml>")
    except PlanError as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
