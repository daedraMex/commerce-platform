import json
import re
from html.parser import HTMLParser

import pytest
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.management import call_command
from django.test import override_settings


class StylesheetParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag != "link":
            return
        attributes = dict(attrs)
        if attributes.get("rel") == "stylesheet" and attributes.get("href"):
            self.hrefs.append(attributes["href"])


@pytest.fixture
def collected_static(tmp_path):
    static_root = tmp_path / "staticfiles"
    with override_settings(DEBUG=False, STATIC_ROOT=static_root):
        call_command("collectstatic", "--noinput", verbosity=0)
        yield static_root


def test_hashed_static_file_is_served_by_the_app_with_a_long_cache(client, collected_static):
    manifest = json.loads((collected_static / "staticfiles.json").read_text(encoding="utf-8"))
    hashed_name = manifest["paths"]["admin/css/base.css"]
    url = staticfiles_storage.url("admin/css/base.css")

    response = client.get(url)

    assert hashed_name in url
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/css")
    assert "immutable" in response["Cache-Control"]
    assert "max-age=315360000" in response["Cache-Control"]


def test_admin_login_page_loads_its_stylesheets_from_the_app(client, collected_static):
    login = client.get("/admin/login/")

    assert login.status_code == 200
    parser = StylesheetParser()
    parser.feed(login.content.decode())
    static_hrefs = [href for href in parser.hrefs if href.startswith("/static/")]
    assert any("admin/css/base." in href for href in static_hrefs)

    for href in static_hrefs:
        response = client.get(href)
        assert response.status_code == 200, href
        assert response["Content-Type"].startswith("text/css")


def test_whitenoise_storage_hashes_static_files_when_the_manifest_exists(collected_static):
    manifest = json.loads((collected_static / "staticfiles.json").read_text(encoding="utf-8"))

    assert re.fullmatch(r"admin/css/base\.[0-9a-f]+\.css", manifest["paths"]["admin/css/base.css"])
