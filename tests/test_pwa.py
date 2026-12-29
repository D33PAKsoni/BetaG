"""Integration tests for BetaG Progressive Web App (PWA) support & privacy guarantees."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_pwa_manifest_endpoint_and_icons() -> None:
    res = client.get("/manifest.webmanifest")
    assert res.status_code == 200
    assert "application/manifest+json" in res.headers.get("content-type", "")

    manifest = res.json()
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/"
    assert manifest["scope"] == "/"
    assert len(manifest["icons"]) >= 3

    purposes = {icon.get("purpose") for icon in manifest["icons"]}
    assert "any" in purposes
    assert "maskable" in purposes

    for icon in manifest["icons"]:
        icon_res = client.get(icon["src"])
        assert icon_res.status_code == 200
        assert icon_res.headers.get("content-type") == "image/png"
        assert icon_res.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_apple_touch_icon_and_favicon() -> None:
    apple_icon = client.get("/static/icons/apple-touch-icon.png")
    assert apple_icon.status_code == 200
    assert apple_icon.content[:8] == b"\x89PNG\r\n\x1a\n"

    fav = client.get("/favicon.ico")
    assert fav.status_code == 200
    assert fav.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_service_worker_root_scope_and_privacy_guardrail() -> None:
    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert "javascript" in sw.headers.get("content-type", "")
    assert sw.headers.get("service-worker-allowed") == "/"
    assert "no-cache" in sw.headers.get("cache-control", "")

    sw_code = sw.text
    # Ensure SW explicitly excludes /api/ routes from caching to preserve zero-PII persistence
    assert 'url.pathname.startsWith("/api/")' in sw_code
    assert 'request.method !== "GET"' in sw_code


def test_index_html_links_pwa_metadata_and_elder_install_ui() -> None:
    home = client.get("/")
    assert home.status_code == 200
    html = home.text
    assert 'rel="manifest" href="/manifest.webmanifest"' in html
    assert 'rel="apple-touch-icon"' in html
    assert 'name="apple-mobile-web-app-capable" content="yes"' in html
    assert 'id="pwa-install-bar"' in html
    assert 'id="pwa-guide-modal"' in html
