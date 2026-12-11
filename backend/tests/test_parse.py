"""POST /parse/text. Tests use the keyword categorizer, so no model is needed."""


def test_parse_text_returns_a_draft_and_saves_nothing(client, user):
    r = client.post("/parse/text", json={"text": "o'n besh ming so'mga taksida bordim",
                                         "user_id": user["id"]})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] and d["amount"] == 15000 and d["type"] == "expense"
    assert d["category"] == "transport" and d["currency"] == "UZS"
    assert d["description"] == "O'n besh ming so'mga taksida bordim"
    assert client.get("/transactions", params={"user_id": user["id"]}).json()["total"] == 0


def test_parse_text_uses_the_users_last_date_as_today(client, user):
    client.post("/transactions", json={"user_id": user["id"], "amount": 1000,
                                       "description": "x", "date": "2026-11-22"})
    d = client.post("/parse/text", json={"text": "kecha 40 ming so'm dorixona",
                                         "user_id": user["id"]}).json()
    assert d["date"] == "2026-11-21" and d["category"] == "health"


def test_parse_text_without_amount(client):
    d = client.post("/parse/text", json={"text": "salom yaxshimisiz"}).json()
    assert not d["ok"] and d["amount"] is None and d["category"] is None
    assert "summa" in d["message"]


def test_parse_text_unknown_user(client):
    r = client.post("/parse/text", json={"text": "15 ming so'm", "user_id": 999})
    assert r.status_code == 404


def test_parse_text_with_several_transactions(client, user):
    d = client.post("/parse/text", json={"text": "taksiga 40 ming va tushlikka 60 ming ketdi",
                                         "user_id": user["id"]}).json()
    assert d["text"] == "taksiga 40 ming va tushlikka 60 ming ketdi"
    assert [(i["amount"], i["category"], i["description"]) for i in d["items"]] == [
        (40_000, "transport", "Taksiga 40 ming"), (60_000, "food", "Tushlikka 60 ming ketdi")]
    # the top level repeats the first one, for clients that read only one draft
    assert d["ok"] and d["amount"] == 40_000 and d["category"] == "transport"


def test_one_transaction_has_one_item(client):
    d = client.post("/parse/text", json={"text": "  non  va sut 20 ming "}).json()
    assert d["text"] == "non va sut 20 ming"
    assert len(d["items"]) == 1 and d["items"][0]["amount"] == 20_000


def test_income_is_other_or_transfer_never_an_expense_category(client, user):
    d = client.post("/parse/text", json={"text": "maosh 5 million va akamdan 500 ming o'tkazma "
                                                 "keldi, tushlikka 60 ming"}).json()
    assert [(i["type"], i["category"]) for i in d["items"]] == [
        ("income", "other"), ("income", "transfer"), ("expense", "food")]
    tx = client.post("/transactions", json={"user_id": user["id"], "amount": 5_000_000,
                                            "type": "income", "description": "maosh kafe"})
    assert tx.json()["category"] == "other"

