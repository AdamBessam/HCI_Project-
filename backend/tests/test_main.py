from fastapi.testclient import TestClient

from backend.main import app


def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "time_scale": 1.0}


def test_admin_and_content_preview_pages_are_local_only():
    # TestClient's client is "testclient", which is not a local address: it stands in for a participant laptop.
    with TestClient(app) as remote:
        for path in ("/admin", "/admin/sessions", "/kit", "/kit/"):
            assert remote.get(path).status_code == 403, path
        assert remote.get("/s/some-token").status_code != 403
        assert remote.get("/kitchen").status_code != 403  # only the /kit page itself
    with TestClient(app, client=("127.0.0.1", 50000)) as local:
        assert local.get("/kit").status_code != 403
