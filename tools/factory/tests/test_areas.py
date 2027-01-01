from pathlib import Path

from factory.areas import AREAS, BACKEND, CONSOLE, STOREFRONT, area_for_path, select_areas


def test_backend_path_selects_only_the_backend_area():
    assert select_areas(["backend/apps/catalog/views.py"]) == (BACKEND,)


def test_console_path_selects_only_the_console_area():
    assert select_areas(["web/console/app/page.tsx"]) == (CONSOLE,)


def test_storefront_path_selects_only_the_storefront_area():
    assert select_areas(["web/storefront/app/page.tsx"]) == (STOREFRONT,)


def test_packages_path_selects_the_console_and_storefront_areas():
    assert select_areas(["packages/api-client/src/index.ts"]) == (CONSOLE, STOREFRONT)


def test_backend_ticket_refreshing_openapi_runs_both_web_areas():
    paths = [
        "backend/apps/catalog/views.py",
        "packages/api-client/openapi.json",
    ]

    assert select_areas(paths) == (BACKEND, CONSOLE, STOREFRONT)


def test_docs_only_ticket_runs_every_area():
    assert select_areas(["docs/factory.md", "AGENTS.md"]) == AREAS


def test_no_paths_runs_every_area():
    assert select_areas([]) == AREAS


def test_area_for_path_ignores_unrelated_files():
    assert area_for_path("docs/factory.md") == ()
    assert area_for_path("mobile/app/src/main.kt") == ()


def test_area_for_path_returns_every_area_covering_the_file():
    assert area_for_path("packages/api-client/src/index.ts") == (CONSOLE, STOREFRONT)
    assert area_for_path("web/storefront/page.tsx") == (STOREFRONT,)


def test_area_scripts_are_relative_to_the_worktree_root():
    assert BACKEND.script == Path("backend") / "scripts" / "check.sh"
    assert CONSOLE.script == Path("web") / "console" / "scripts" / "check.sh"
    assert STOREFRONT.script == Path("web") / "storefront" / "scripts" / "check.sh"


def test_web_areas_check_a_port_and_keep_playwright_reports():
    assert BACKEND.port is None
    assert CONSOLE.port == 3000
    assert STOREFRONT.port == 3001
    assert CONSOLE.reports == (
        Path("web") / "console" / "test-results",
        Path("web") / "console" / "playwright-report",
    )
    assert STOREFRONT.reports == (
        Path("web") / "storefront" / "test-results",
        Path("web") / "storefront" / "playwright-report",
    )
