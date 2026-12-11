"""Bot reply formatting (no Telegram, no network)."""
import re

import texts


def test_saved_expense():
    tx = {"type": "expense", "date": "2026-05-12", "amount": 30000.0, "category": "food",
          "description": "O'n ikkinchi mayda o'ttiz ming so'mga ovqatlandim"}
    out = texts.saved(tx)
    assert out.startswith("Hisobotga qo'shildi ✅")
    assert "Chiqim:" in out and "Sana: 12.05.2026" in out and "Summa: UZS 30 000" in out
    assert "Kategoriya: 🍽️ Oziq-ovqat" in out and "/undo" in out


def test_saved_income():
    tx = {"type": "income", "date": "2026-11-22", "amount": 3_000_000, "category": "other",
          "description": "Maosh oldim"}
    out = texts.saved(tx)
    assert "Kirim:" in out and "UZS 3 000 000" in out


def test_not_understood_uses_the_parser_message():
    assert texts.not_understood({"ok": False, "message": "Summa yo'q."}) == "Summa yo'q."
    assert texts.not_understood({"ok": False, "message": None}) == texts.NOT_UNDERSTOOD


def test_start_lists_commands_and_the_linked_account():
    assert "/new 5000000" in texts.START and "/forecast" in texts.START
    assert "Hisobingiz tayyor" not in texts.start()
    # the account is confirmed by name; a raw user id is never shown to the user
    assert "Dilnoza" in texts.start({"id": 7, "name": "Dilnoza"})
    assert "7" not in texts.start({"id": 7, "name": "Dilnoza"}).split("Hisobingiz")[1]
    assert "Hisobingiz tayyor." in texts.start({"id": 7})
    assert "ID" not in texts.linked({"id": 7, "name": "Dilnoza", "monthly_income": 5_000_000})
    # Telegram rejects HTML with unknown tags: only <b> and <i> are used
    assert set(re.findall(r"</?(\w+)>", texts.START)) <= {"b", "i"}
    assert all(c.islower() and len(d) <= 256 for c, d in texts.COMMANDS)


def test_forecast_warns_above_income():
    f = {"predicted_amount": 6_000_000, "monthly_income": 5_000_000, "start_date": "2026-11-23",
         "end_date": "2026-12-22", "model": "lstm-h32"}
    assert "⚠️" in texts.forecast(f) and "1 000 000" in texts.forecast(f)
    f["predicted_amount"] = 2_500_000
    assert "50%" in texts.forecast(f)


def test_stats_and_alerts():
    data = {"total": 300000, "categories": [
        {"category": "food", "total": 200000, "share": 2 / 3, "count": 5},
        {"category": "transport", "total": 100000, "share": 1 / 3, "count": 3}]}
    out = texts.stats(data, "2026-10-24", "2026-11-22")
    assert "Oziq-ovqat: 200 000 so'm (67%)" in out and "Jami: 300 000" in out
    assert texts.alerts({"alerts": []}).startswith("✅")
    assert "🔴" in texts.alerts({"alerts": [{"severity": "danger", "message": "x"}]})


def test_saved_many_lists_each_and_the_total():
    txs = [{"type": "expense", "date": "2026-11-22", "amount": 40000, "category": "transport",
            "description": "Taxi ga 40ming"},
           {"type": "expense", "date": "2026-11-22", "amount": 60000, "category": "food",
            "description": "Tushlikka 60ming ketdi"}]
    out = texts.saved_many(txs)
    assert out.startswith("Hisobotga qo'shildi ✅ (2 ta)")
    assert "1) Chiqim, 22.11.2026" in out and "2) Chiqim" in out
    assert "🚕 Transport" in out and "🍽️ Oziq-ovqat" in out
    assert "Jami chiqim: UZS 100 000" in out and "/undo" in out
    assert texts.undone(2) == "🗑️ Oxirgi 2 ta yozuv o'chirildi."


def test_voice_texts():
    assert "🎙" not in texts.start()          # no voice hint while voice is off
    assert "Ovozli xabar" in texts.start(voice=True)
    assert "Dilnoza" in texts.start({"id": 7, "name": "Dilnoza"}, voice=True)
    assert texts.heard("Tushlikka 45 ming") == "🎙️ Eshitdim: «Tushlikka 45 ming»"
    assert set(re.findall(r"</?(\w+)>", texts.start(voice=True))) <= {"b", "i"}


def test_forecast_shows_income_this_month_with_extra():
    f = {"predicted_amount": 4_000_000, "monthly_income": 5_000_000,
         "income_this_month": 6_000_000, "extra_income": 1_000_000,
         "start_date": "2026-11-23", "end_date": "2026-12-22", "model": "lstm-h32"}
    out = texts.forecast(f)
    assert "6 000 000" in out and "1 000 000" in out and "67%" in out
    del f["income_this_month"], f["extra_income"]   # older backend: stated income only
    assert "5 000 000" in texts.forecast(f)
