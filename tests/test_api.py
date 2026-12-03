from fastapi.testclient import TestClient
import pytest

from backend import main, store


@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(store,"RUNTIME",tmp_path)
    monkeypatch.setattr(store,"DB",tmp_path/"test.sqlite3")
    with TestClient(main.app) as test:
        yield test


def create(client,email):
    return client.post("/api/register",json={"email":email,"password":"local-fixture-password"})


def test_account_session_can_be_revoked(client):
    assert client.get("/api/account").status_code==401
    registered=create(client,"primary@example.test")
    assert registered.status_code==201
    assert client.get("/api/account").json()=={"email":"primary@example.test"}
    assert "httponly" in registered.headers["set-cookie"].lower()
    assert "samesite=strict" in registered.headers["set-cookie"].lower()
    assert client.post("/api/logout").status_code==200
    assert client.get("/api/account").status_code==401


def test_job_output_is_private(client,monkeypatch):
    assert create(client,"owner@example.test").status_code==201
    from concurrent.futures import ThreadPoolExecutor
    fake_result={"id":"fixture","date":"2021-01-01"}
    def fake(payload,output,model):
        output.mkdir(parents=True)
        (output/"observation.webp").write_bytes(b"test")
        return fake_result
    monkeypatch.setattr(main,"analyze",fake)
    with ThreadPoolExecutor(max_workers=1) as pool:
        monkeypatch.setattr(main,"POOL",pool)
        queued=client.post("/api/jobs",json={"id":"fixture","bounds":[88.54,21.84,88.87,22.12]})
        assert queued.status_code==202
    job=queued.json()["id"]
    assert client.get(f"/api/jobs/{job}").json()["state"]=="done"
    asset=client.get(f"/api/jobs/{job}/assets/observation.webp")
    assert asset.status_code==200 and asset.headers["cache-control"]=="private, no-store"
    with TestClient(main.app) as stranger:
        assert create(stranger,"stranger@example.test").status_code==201
        assert stranger.get(f"/api/jobs/{job}").status_code==404
        assert stranger.get(f"/api/jobs/{job}/assets/observation.webp").status_code==404
    assert client.delete(f"/api/jobs/{job}").status_code==200


def test_job_bounds_and_cross_site_requests(client):
    assert create(client,"bounds@example.test").status_code==201
    body={"id":"fixture","bounds":[88.54,21.84,88.87,22.12],"points":[[88.5,21.8],[88.6,21.9],[88.7,22.0]]}
    assert client.post("/api/jobs",json=body).status_code==400
    assert client.post("/api/logout",headers={"Sec-Fetch-Site":"cross-site"}).status_code==403
