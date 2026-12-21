from pathlib import Path

import yaml

COMPOSE_FILE = Path(__file__).resolve().parents[3] / "docker-compose.prod.yml"

EXPECTED_SERVICES = {
    "api",
    "worker",
    "beat",
    "console",
    "migrate",
    "postgres",
    "redis",
}
BACKEND_SERVICES = {"api", "worker", "beat", "migrate"}
OBSERVABILITY_AND_BACKUP_VARIABLES = {
    "SENTRY_DSN",
    "SENTRY_ENVIRONMENT",
    "BETTER_STACK_STALE_PHOTO_HEARTBEAT_URL",
    "BETTER_STACK_BACKUP_HEARTBEAT_URL",
    "BETTER_STACK_RESOURCES_HEARTBEAT_URL",
    "R2_BACKUP_BUCKET_NAME",
    "R2_BACKUP_ACCESS_KEY_ID",
    "R2_BACKUP_SECRET_ACCESS_KEY",
    "BACKUP_AGE_RECIPIENT",
    "BACKUP_ENVIRONMENT",
}


def load_services():
    return yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))["services"]


def command_text(service):
    command = service.get("command", "")
    if isinstance(command, str):
        return command
    return "\n".join(str(part) for part in command)


def labels(service):
    raw = service["labels"]
    if isinstance(raw, dict):
        return raw
    return dict(label.split("=", 1) for label in raw)


def test_compose_has_the_expected_services():
    assert set(load_services()) == EXPECTED_SERVICES


def test_postgres_redis_and_web_services_publish_no_host_ports():
    services = load_services()

    for name in EXPECTED_SERVICES:
        assert not services[name].get("ports"), f"{name} must not publish a host port"

    assert services["api"]["expose"] == ["8000"]
    assert services["console"]["expose"] == ["3000"]


def test_every_service_has_a_memory_limit():
    for name, service in load_services().items():
        assert service.get("mem_limit"), f"{name} has no mem_limit"
        limits = service.get("deploy", {}).get("resources", {}).get("limits", {})
        assert limits.get("memory"), f"{name} has no deploy memory limit"


def test_api_worker_and_beat_share_the_backend_image():
    services = load_services()
    images = {services[name]["image"] for name in BACKEND_SERVICES}

    assert len(images) == 1


def test_migrations_run_once_before_api_worker_and_beat():
    services = load_services()
    migrate = services["migrate"]

    assert "migrate" in command_text(migrate)
    assert migrate["restart"] == "no"

    for name in {"api", "worker", "beat"}:
        dependency = services[name]["depends_on"]["migrate"]
        assert dependency["condition"] == "service_completed_successfully"

    for name in {"worker", "beat"}:
        command = command_text(services[name])
        assert "worker" in command or "beat" in command
        assert "migrate" not in command


PRIVATE_SERVICES = ("postgres", "redis", "migrate", "worker", "beat")


def test_data_and_background_services_stay_on_the_project_network():
    # Staging and production share dokploy-network on one VPS. A service on it registers its
    # name (postgres, redis) as a DNS alias there, so two environments would resolve each
    # other's database and broker. Only the project's own network may carry them.
    compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
    services = compose["services"]
    private = compose["networks"]["private"]

    assert private.get("external") is not True
    assert "name" not in private, "a fixed name would be shared by both environments"
    for name in PRIVATE_SERVICES:
        assert services[name]["networks"] == ["private"], f"{name} must not join dokploy-network"


def test_only_traefik_facing_services_join_the_dokploy_network():
    compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
    services = compose["services"]

    assert compose["networks"]["dokploy-network"]["external"] is True
    assert compose["networks"]["dokploy-network"]["name"] == "dokploy-network"
    # The API reaches Postgres and Redis on the project network; Traefik reaches it on
    # dokploy-network. The console only talks to the API through API_BASE_URL.
    assert sorted(services["api"]["networks"]) == ["dokploy-network", "private"]
    assert services["console"]["networks"] == ["dokploy-network"]
    joined = {
        name for name, service in services.items() if "dokploy-network" in service["networks"]
    }
    assert joined == {"api", "console"}


def test_api_and_console_have_traefik_routers():
    services = load_services()

    for name, port in (("api", "8000"), ("console", "3000")):
        service_labels = labels(services[name])
        assert service_labels["traefik.enable"] == "true"
        assert service_labels["traefik.docker.network"] == "dokploy-network"

        prefix = f"${{COMPOSE_PROJECT_NAME}}-{name}"
        assert "Host(" in service_labels[f"traefik.http.routers.{prefix}.rule"]
        assert service_labels[f"traefik.http.routers.{prefix}.entrypoints"] == "websecure"
        assert service_labels[f"traefik.http.routers.{prefix}.tls.certresolver"] == "letsencrypt"
        assert service_labels[f"traefik.http.services.{prefix}.loadbalancer.server.port"] == port


def test_api_has_a_label_router_for_the_label_host():
    service_labels = labels(load_services()["api"])
    prefix = "${COMPOSE_PROJECT_NAME}-label"
    rule = service_labels[f"traefik.http.routers.{prefix}.rule"]

    assert rule == "Host(`${LABEL_HOST:-${API_DOMAIN:-disabled.invalid}}`)"
    assert service_labels[f"traefik.http.routers.{prefix}.entrypoints"] == "websecure"
    assert service_labels[f"traefik.http.routers.{prefix}.tls.certresolver"] == "letsencrypt"
    # Same port, same backend: the label router reuses the API's Traefik service.
    assert service_labels[f"traefik.http.routers.{prefix}.service"] == "${COMPOSE_PROJECT_NAME}-api"


def test_every_router_names_one_service_its_container_defines():
    # Traefik links a router to a service automatically only when its container defines
    # exactly one service. With two and no explicit `.service`, it drops every router of
    # that container, so the host answers Traefik's own "404 page not found".
    services = load_services()

    for name in ("api", "console"):
        service_labels = labels(services[name])
        routers = {
            key.split(".")[3] for key in service_labels if key.startswith("traefik.http.routers.")
        }
        defined = {
            key.split(".")[3] for key in service_labels if key.startswith("traefik.http.services.")
        }
        assert len(defined) == 1, f"{name} defines {sorted(defined)}"
        for router in routers:
            target = service_labels.get(f"traefik.http.routers.{router}.service")
            assert target in defined, f"{router} on {name} must name one of {sorted(defined)}"


def test_traefik_router_and_service_names_are_unique_per_environment():
    services = load_services()

    for name in ("api", "console"):
        for key in labels(services[name]):
            if key.startswith("traefik.http.routers.") or key.startswith("traefik.http.services."):
                assert "${" in key, f"{key} is the same in staging and production"


def test_api_healthcheck_sends_a_host_allowed_by_allowed_hosts():
    api = load_services()["api"]
    test = api["healthcheck"]["test"]
    command = test if isinstance(test, str) else " ".join(test)
    environment = api["environment"]
    allowed = str(environment.get("ALLOWED_HOSTS", ""))
    sends_host_header = "-H" in command or "--header" in command
    host_allowed = "127.0.0.1" in allowed or "localhost" in allowed
    uses_loopback = "127.0.0.1" in command or "localhost" in command

    assert (not uses_loopback) or sends_host_header or host_allowed
    assert "Host:" in command


def test_every_service_has_a_healthcheck():
    for name, service in load_services().items():
        assert service.get("healthcheck", {}).get("test"), f"{name} has no healthcheck"


def test_every_service_rotates_json_logs():
    for service in load_services().values():
        logging = service["logging"]
        assert logging["driver"] == "json-file"
        assert logging["options"]["max-size"] == "10m"
        assert logging["options"]["max-file"] == "3"


def test_api_worker_and_beat_receive_observability_and_backup_settings():
    services = load_services()

    for name in BACKEND_SERVICES:
        environment = services[name]["environment"]
        missing = OBSERVABILITY_AND_BACKUP_VARIABLES - set(environment)
        assert missing == set(), f"{name} is missing {sorted(missing)}"


APP_SERVICES = ("api", "worker", "beat", "migrate", "console")


def test_app_services_always_pull_so_a_moved_alias_is_deployed():
    # The pipeline deploys by moving :staging / :prod to a new digest (ADR-0036, #264);
    # without pull_policy: always, `compose up` keeps the image it already has.
    services = load_services()

    for name in APP_SERVICES:
        assert services[name]["pull_policy"] == "always", name


def test_the_version_comes_from_the_image_not_the_environment():
    # A moving alias keeps the same Dokploy variables, so only the image can say which
    # commit runs; the health gate compares it with the commit it deployed.
    raw = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))

    assert "APP_VERSION" not in raw["x-backend-environment"]
    assert "SENTRY_RELEASE" not in raw["x-console-environment"]


def test_migrate_checks_the_deploy_and_can_back_up_before_migrating():
    migrate = load_services()["migrate"]
    command = command_text(migrate)

    check = command.index("manage.py check --deploy")
    backup = command.index("manage.py backup_database --mode predeploy")
    migration = command.index("manage.py migrate --noinput")
    assert check < backup < migration
    assert '"$${PREDEPLOY_BACKUP:-}" = "1"' in command
    assert command.count("&&") >= 2, "a failed check or backup must stop the migration"
    assert migrate["environment"]["PREDEPLOY_BACKUP"] == "${PREDEPLOY_BACKUP:-}"
    assert migrate["environment"]["SECRET_KEY"] == "${SECRET_KEY}"


def test_backend_and_console_report_to_their_own_sentry_projects():
    # One shared Dokploy variable would send backend errors to the console project.
    raw = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))

    assert raw["x-backend-environment"]["SENTRY_DSN"] == "${BACKEND_SENTRY_DSN}"
    assert raw["x-console-environment"]["SENTRY_DSN"] == "${CONSOLE_SENTRY_DSN}"
