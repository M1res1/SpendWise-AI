"""First-start demo data (app/bootstrap.py), run by the Docker image."""
from pathlib import Path

from app import bootstrap

REAL_GENERATOR = Path(__file__).resolve().parents[2] / "data" / "generate.py"


def test_loads_demo_data_once(client, monkeypatch):
    monkeypatch.setattr(bootstrap, "GENERATOR", REAL_GENERATOR)
    bootstrap.main()
    assert client.get("/users/50").status_code == 200
    total = client.get("/transactions", params={"user_id": 1, "limit": 1}).json()["total"]
    assert total > 100

    # second start: data is kept, nothing is reloaded
    client.post("/transactions", json={"user_id": 1, "amount": 1000, "description": "x"})
    bootstrap.main()
    assert client.get("/transactions", params={"user_id": 1, "limit": 1}).json()["total"] == total + 1


def test_does_nothing_when_switched_off(client, monkeypatch):
    monkeypatch.setenv("AUTO_SEED", "0")
    monkeypatch.setattr(bootstrap, "GENERATOR", REAL_GENERATOR)
    bootstrap.main()
    assert client.get("/users/1").status_code == 404
