def test_create_and_get_user(client):
    r = client.post("/users", json={"name": "Madina", "monthly_income": 5_500_000})
    assert r.status_code == 201
    body = r.json()
    assert body["monthly_income"] == 5_500_000
    assert client.get(f"/users/{body['id']}").json()["name"] == "Madina"


def test_user_validation_and_404(client):
    assert client.post("/users", json={"monthly_income": -1}).status_code == 422
    r = client.get("/users/999")
    assert r.status_code == 404
    assert "not found" in r.json()["detail"]


def test_transaction_auto_category(client, user):
    r = client.post("/transactions", json={
        "user_id": user["id"], "date": "2026-11-20", "amount": 55_000,
        "description": "Korzinka do'koni xaridi"})
    assert r.status_code == 201
    assert r.json()["category"] == "food"
    assert r.json()["category_source"] == "model"


def test_transaction_user_category_wins(client, user):
    r = client.post("/transactions", json={
        "user_id": user["id"], "amount": 10_000, "description": "Korzinka",
        "category": "Shopping"})
    assert r.json()["category"] == "shopping"
    assert r.json()["category_source"] == "user"


def test_transaction_validation(client, user):
    base = {"user_id": user["id"], "amount": 1000, "description": "x"}
    assert client.post("/transactions", json={**base, "amount": 0}).status_code == 422
    assert client.post("/transactions", json={**base, "type": "loan"}).status_code == 422
    assert client.post("/transactions", json={**base, "category": "cars"}).status_code == 422
    assert client.post("/transactions", json={**base, "user_id": 999}).status_code == 404


def test_list_transactions_date_filter(client, user):
    for d in ["2026-10-01", "2026-11-05", "2026-11-20", "2026-12-01"]:
        client.post("/transactions", json={"user_id": user["id"], "date": d,
                                           "amount": 1000, "description": "Metro"})
    r = client.get("/transactions", params={"user_id": user["id"],
                                            "from": "2026-11-01", "to": "2026-11-30"})
    body = r.json()
    assert body["total"] == 2
    assert [t["date"] for t in body["items"]] == ["2026-11-20", "2026-11-05"]  # newest first
    bad = client.get("/transactions", params={"user_id": user["id"],
                                              "from": "2026-12-01", "to": "2026-11-01"})
    assert bad.status_code == 422


def test_delete_transaction(client, user):
    tx = client.post("/transactions", json={"user_id": user["id"], "amount": 1000,
                                            "description": "Metro"}).json()
    assert client.delete(f"/transactions/{tx['id']}").status_code == 204
    assert client.delete(f"/transactions/{tx['id']}").status_code == 404


def test_list_users_returns_every_account(client):
    made = [client.post("/users", json={"name": n, "monthly_income": 4_000_000}).json()
            for n in ("Dilnoza", "Jasur")]
    r = client.get("/users")
    assert r.status_code == 200
    listed = r.json()
    assert [u["id"] for u in made] == [u["id"] for u in listed]
    assert [u["name"] for u in listed] == ["Dilnoza", "Jasur"]
