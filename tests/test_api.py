import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from agora import api


def test_preview(tmp_path, monkeypatch):
    class Encoder:
        def fits_query(self, message):
            return True

    client = TestClient(api.create_app(tmp_path, encoder=Encoder()), base_url="http://localhost")
    assert client.get("/api/people").json()["live"] is False
    assert client.post("/api/start", json={"person": "invalid"}).status_code == 404
    body = client.post("/api/start", json={"person": "graham"}).json()
    assert client.post("/api/ask", json={**body, "message": " "}).status_code == 422
    assert client.post("/api/history", json=body, headers={"origin": "null"}).status_code == 403
    assert client.post("/api/history", json={"session": "0" * 32}).status_code == 404

    def preview(store, snapshot, message, encoder):
        assert snapshot["turns"][0]["user_message"] == "first"
        return {"request": {"evidence": {"E1": {"text": "passage"}}}}

    monkeypatch.setattr(api, "retrieve_snapshot", preview)
    response = client.post("/api/ask", json=dict(body, message="second", previous="first"))
    assert response.json() == {"status": "preview", "sources": [{"text": "passage"}]}
    assert client.post("/api/history", json=body).json()["turns"] == []
