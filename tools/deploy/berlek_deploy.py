#!/usr/bin/env python3
"""Deploy one Dokploy Compose project from a GitHub Actions run, over a forced SSH command.

Installed on the VPS as /usr/local/bin/berlek-deploy and reached only through
`authorized_keys` entries of the `deploy` user that pin the environment:

    restrict,command="/usr/local/bin/berlek-deploy staging" ssh-ed25519 AAAA... github-staging
    restrict,command="/usr/local/bin/berlek-deploy production" ssh-ed25519 AAAA... github-production

The caller can only ask for `deploy [title]`. The environment comes from the key, so
the staging key can never deploy production. The Dokploy API key stays on the VPS in
CONFIG_PATH and is never sent back. The script triggers `compose.deploy` on the
dashboard at localhost:3000 (closed from outside) and waits for that deployment to end.
Python 3 standard library only: the VPS runs it with the system interpreter.
"""

import json
import re
import sys
import time
import urllib.error
import urllib.request

CONFIG_PATH = "/etc/berlek-deploy/config.json"
DOKPLOY_URL = "http://localhost:3000/api"
ENVIRONMENTS = ("staging", "production")
POLL_SECONDS = 5
TIMEOUT_SECONDS = 900
TITLE_MAX = 100
FINISHED_OK = {"done"}
FINISHED_FAILED = {"error", "cancelled"}


class DeployError(Exception):
    """A deploy that must stop the run; the message is safe to print."""


def parse_command(original_command):
    """Accept only `deploy [title]` and return a safe title."""
    words = (original_command or "").split()
    if not words or words[0] != "deploy":
        raise DeployError("Only 'deploy [title]' is allowed.")
    title = re.sub(r"[^A-Za-z0-9 ._:#-]", "", " ".join(words[1:]))[:TITLE_MAX].strip()
    return title or "GitHub Actions deploy"


def load_config(environment, path=None):
    path = path or CONFIG_PATH
    if environment not in ENVIRONMENTS:
        raise DeployError(f"Unknown environment {environment!r}.")
    try:
        with open(path, encoding="utf-8") as handle:
            config = json.load(handle)
    except (OSError, ValueError) as error:
        raise DeployError(f"Cannot read {path}: {error.__class__.__name__}.") from None
    api_key = config.get("api_key", "")
    compose_id = config.get("compose_ids", {}).get(environment, "")
    if not api_key or not compose_id:
        raise DeployError(f"{path} needs api_key and compose_ids.{environment}.")
    return api_key, compose_id


class Dokploy:
    def __init__(self, api_key, base_url=DOKPLOY_URL, opener=None):
        self._api_key = api_key
        self._base_url = base_url
        self._open = opener or urllib.request.urlopen

    def _call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            f"{self._base_url}/{path}",
            data=data,
            method=method,
            headers={"x-api-key": self._api_key, "Content-Type": "application/json"},
        )
        try:
            with self._open(request, timeout=30) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            raise DeployError(f"Dokploy {path} answered HTTP {error.code}.") from None
        except (urllib.error.URLError, OSError) as error:
            raise DeployError(f"Dokploy {path} unreachable: {error.__class__.__name__}.") from None
        return json.loads(raw) if raw else None

    def deployments(self, compose_id):
        result = self._call("GET", f"deployment.allByCompose?composeId={compose_id}")
        return result if isinstance(result, list) else []

    def deploy(self, compose_id, title):
        self._call("POST", "compose.deploy", {"composeId": compose_id, "title": title})


def run(environment, original_command, dokploy, compose_id, sleep=time.sleep, clock=time.monotonic):
    """Trigger one deployment and wait for it; return the final status."""
    title = parse_command(original_command)
    seen = {item.get("deploymentId") for item in dokploy.deployments(compose_id)}
    print(f"Deploying {environment}: {title}", flush=True)
    dokploy.deploy(compose_id, title)
    deadline = clock() + TIMEOUT_SECONDS
    status = "queued"
    while clock() < deadline:
        new = [
            item for item in dokploy.deployments(compose_id) if item.get("deploymentId") not in seen
        ]
        if new:
            current = str(new[0].get("status", "")).lower()
            if current != status:
                status = current
                print(f"Dokploy deployment status: {status}", flush=True)
            if status in FINISHED_OK:
                return status
            if status in FINISHED_FAILED:
                raise DeployError(f"Dokploy deployment ended with status {status}.")
        sleep(POLL_SECONDS)
    raise DeployError(f"Dokploy deployment still {status} after {TIMEOUT_SECONDS}s.")


def main(argv, environ):
    if len(argv) != 2:
        print("usage: berlek-deploy {staging|production}", file=sys.stderr)
        return 2
    environment = argv[1]
    try:
        api_key, compose_id = load_config(environment)
        run(environment, environ.get("SSH_ORIGINAL_COMMAND", ""), Dokploy(api_key), compose_id)
    except DeployError as error:
        print(f"berlek-deploy: {error}", file=sys.stderr)
        return 1
    print(f"Deployed {environment}.", flush=True)
    return 0


if __name__ == "__main__":
    import os

    sys.exit(main(sys.argv, os.environ))
