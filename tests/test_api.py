import asyncio
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from accesspath.clock import NY
from server.app import create_app
from server.database import Base, connect
from server.settings import Settings

from .conftest import load


@pytest.fixture
def feeds():
    rows = load("mta")
    now = datetime.now(NY)
    out = {**rows[0], "outagedate": f"{now - timedelta(days=1):%m/%d/%Y %I:%M:%S %p}",
           "estimatedreturntoservice": f"{now + timedelta(days=2):%m/%d/%Y %I:%M:%S %p}"}  # fmt: skip
    return {"mta": [out, *rows[6:]], "streets": load("streets")}


@pytest.fixture
def client(tmp_path, feeds):
    url = f"sqlite:///{tmp_path}/t.db"
    Base.metadata.create_all(connect(url).kw["bind"])

    async def fetch():
        return feeds

    app = create_app(Settings(database_url=url, requests_per_minute=8), fetch, schedule=False)
    with TestClient(app) as c:
        yield c


def signup(client):
    return {"Authorization": f"Bearer {client.post('/users').json()['token']}"}


def plan_body(feeds):
    return {"label": "Commute", "place": "station:153-a15",
            "start": (datetime.now(NY) + timedelta(hours=5)).isoformat()}  # fmt: skip


def test_health_and_ask(client):
    assert client.get("/health").json()["status"] == "ok"
    r = client.post("/ask", json={"text": "Class in Butler Library tomorrow at 10am"})
    assert r.status_code == 200 and r.json()["sources"]
    assert client.post("/ask", json={"text": ""}).status_code == 422


def test_users_cannot_see_or_change_each_others_plans(client, feeds):
    a, b = signup(client), signup(client)
    created = client.post("/plans", json=plan_body(feeds), headers=a)
    assert created.status_code == 201
    plan = created.json()
    assert len(client.get("/plans", headers=a).json()) == 1
    assert client.get("/plans", headers=b).json() == []
    assert client.delete(f"/plans/{plan['id']}", headers=b).status_code == 404
    assert client.patch(f"/plans/{plan['id']}?paused=true", headers=b).status_code == 404
    assert client.get("/alerts", headers=b).json() == []
    assert client.get("/plans").status_code == 401


def test_background_refresh_alerts_once_and_delete_removes_everything(client, feeds):
    h = signup(client)
    client.post("/plans", json=plan_body(feeds), headers=h)
    first = client.get("/alerts", headers=h).json()
    assert first and "Elevator" in first[0]["detail"]
    assert asyncio.run(client.app.state.refresh()) == 0
    assert client.get("/alerts", headers=h).json() == first
    assert client.delete("/me", headers=h).status_code == 204
    assert client.get("/plans", headers=h).status_code == 401


def test_rate_limit(client):
    codes = [client.post("/ask", json={"text": "Butler Library"}).status_code for _ in range(9)]
    assert codes[:8] == [200] * 8 and codes[8] == 429


def test_calendar_needs_consent(client):
    assert client.post("/calendar", json={"ics": "BEGIN:VCALENDAR", "consent": False}).status_code == 422


def test_logs_do_not_contain_requests(client, caplog):
    caplog.set_level("INFO")
    client.post("/ask", json={"text": "private appointment in Butler Library tomorrow"})
    assert "private appointment" not in caplog.text and '"event": "ask"' in caplog.text


def test_stateless_check_stores_nothing(client, feeds):
    r = client.post("/check", json=[{"id": "x", **plan_body(feeds)}]).json()
    assert r["alerts"] and r["plans"][0]["seen"]
    assert client.get("/plans", headers=signup(client)).json() == []
