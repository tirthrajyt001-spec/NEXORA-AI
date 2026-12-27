"""Integration test for single-app SPA static serving via FRONTEND_DIST_DIR."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app


def test_single_app_spa_serving_and_api_404_isolation(tmp_path: Path, monkeypatch) -> None:
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>NEXORA_SPA_OK</body></html>", encoding="utf-8")
    (assets_dir / "bundle.js").write_text("console.log('ok');", encoding="utf-8")
    secret_outside = tmp_path / "secret.txt"
    secret_outside.write_text("DO_NOT_LEAK", encoding="utf-8")

    settings = get_settings()
    monkeypatch.setattr(settings, "frontend_dist_dir", str(dist_dir))

    app = create_app()
    with TestClient(app) as tc:
        # Root serves React SPA
        r_root = tc.get("/")
        assert r_root.status_code == 200
        assert "NEXORA_SPA_OK" in r_root.text

        # Client-side deep route serves index.html
        r_route = tc.get("/documents")
        assert r_route.status_code == 200
        assert "NEXORA_SPA_OK" in r_route.text

        # Static asset serves JS
        r_asset = tc.get("/assets/bundle.js")
        assert r_asset.status_code == 200
        assert "console.log('ok')" in r_asset.text

        # API route still returns JSON 404 (never HTML fallback)
        r_api_404 = tc.get("/api/v1/nonexistent-endpoint")
        assert r_api_404.status_code == 404
        assert r_api_404.headers["content-type"].startswith("application/json")

        # Path traversal cannot escape dist_dir
        r_trav = tc.get("/%2e%2e/secret.txt")
        assert "DO_NOT_LEAK" not in r_trav.text
