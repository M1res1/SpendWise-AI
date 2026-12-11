"""The rule parser that turns a spoken/typed Uzbek sentence into amount, type and date."""
from datetime import date

import pytest

from app.services.entry_parser import parse_entries, parse_entry

TODAY = date(2026, 11, 22)


@pytest.mark.parametrize("text, amount, tx_type, day", [
    # amounts written as number words
    ("o'n besh ming so'mga taksida bordim", 15_000, "expense", TODAY),
    ("O'n ikkinchi mayda o'ttiz ming so'mga ovqatlandim", 30_000, "expense", date(2026, 5, 12)),
    ("ikki yuz ellik ming so'mga kurs uchun to'ladim", 250_000, "expense", TODAY),
    ("bir yarim million so'mga telefon oldim", 1_500_000, "expense", TODAY),
    ("yarim million so'm kommunal to'lov", 500_000, "expense", TODAY),
    ("maosh oldim uch million so'm", 3_000_000, "income", TODAY),
    ("bir million ikki yuz ming so'm maosh tushdi", 1_200_000, "income", TODAY),
    ("poizdga yuz ming so'm xarajat qildim", 100_000, "expense", TODAY),
    ("Korzinkadan to'qson besh ming so'mlik oziq-ovqat", 95_000, "expense", TODAY),
    ("yigirma ming so'mga taksiga tushdim", 20_000, "expense", TODAY),  # not income
    # amounts written as digits
    ("Korzinka 55000", 55_000, "expense", TODAY),
    ("Yandex Go 32 000 so'm", 32_000, "expense", TODAY),
    ("1 500 000 so'm oylik", 1_500_000, "income", TODAY),
    ("2.5 million maosh", 2_500_000, "income", TODAY),
    ("Earned 1mln", 1_000_000, "income", TODAY),
    ("Salary 5 mln", 5_000_000, "income", TODAY),
    ("Freelance 2 mln", 2_000_000, "income", TODAY),
    ("Keshbek 20 ming", 20_000, "income", TODAY),
    ("Премия 800 000", 800_000, "income", TODAY),
    ("freelancerga 200 ming to'ladim", 200_000, "expense", TODAY),  # paying wins
    ("15ming somga non oldim", 15_000, "expense", TODAY),
    ("oylik internet to'lovi 120 ming", 120_000, "expense", TODAY),  # payment, not salary
    # dates
    ("kecha 40 ming so'mga dorixona", 40_000, "expense", date(2026, 11, 21)),
    ("o'tgan kuni 70 ming so'm kafe", 70_000, "expense", date(2026, 11, 20)),
    ("12 mayda 30 ming so'm", 30_000, "expense", date(2026, 5, 12)),
    ("12-may 2025 yil 45 ming so'm kino", 45_000, "expense", date(2025, 5, 12)),
    ("20.11 kuni 60 ming so'm", 60_000, "expense", date(2026, 11, 20)),
    ("dekabrda 80 ming so'm", 80_000, "expense", date(2025, 12, 1)),  # December -> last year
    ("o'n beshinchi noyabrda yuz ming so'm benzin", 100_000, "expense", date(2026, 11, 15)),
    ("2026 yil 5 noyabr 25 ming so'm", 25_000, "expense", date(2026, 11, 5)),
    # small amounts only with a currency word; counts are not amounts
    ("500 so'm metro", 500, "expense", TODAY),
    # thousands separators people type
    ("Korzinka 40,000 so'm", 40_000, "expense", TODAY),
    ("dorixona 25.000", 25_000, "expense", TODAY),
    ("telefon 1.500.000 so'm", 1_500_000, "expense", TODAY),
    ("uchta non oldim 12 ming so'mga", 12_000, "expense", TODAY),
    ("birga ellik ming so'm tushlik qildik", 50_000, "expense", TODAY),
])
def test_parses_amount_type_and_date(text, amount, tx_type, day):
    e = parse_entry(text, TODAY)
    assert e.ok, e.message
    assert (e.amount, e.type, e.date, e.currency) == (amount, tx_type, day, "UZS")


@pytest.mark.parametrize("text", [
    "salom yaxshimisiz",
    "bugun havo zo'r ekan",
    "taksida bordim",          # no amount
    "uchta non oldim",         # a count, not money
    "2026 yilda",              # a year, not money
    "",
])
def test_no_amount_is_rejected(text):
    e = parse_entry(text, TODAY)
    assert not e.ok and e.amount is None and "summa" in e.message


def test_foreign_currency_is_rejected_not_converted():
    e = parse_entry("uch ming dollar maosh oldim", TODAY)
    assert not e.ok and e.amount is None and "so'm" in e.message
    assert e.type == "income"


def _short(entries):
    return [(e.amount, e.type, e.date, e.text) for e in entries]


@pytest.mark.parametrize("text, expected", [
    # the shared verb at the end ("ketdi") belongs to both
    ("taxi ga 40ming va tushlikka 60ming ketdi",
     [(40_000, "expense", TODAY, "taxi ga 40ming"),
      (60_000, "expense", TODAY, "tushlikka 60ming ketdi")]),
    # the day said once at the start is for every part
    ("kecha taksiga 40 ming, tushlikka 60 ming",
     [(40_000, "expense", date(2026, 11, 21), "kecha taksiga 40 ming"),
      (60_000, "expense", date(2026, 11, 21), "tushlikka 60 ming")]),
    # ... and a day said at the end too
    ("taksiga 40 ming va tushlikka 60 ming, hammasi kecha",
     [(40_000, "expense", date(2026, 11, 21), "taksiga 40 ming"),
      (60_000, "expense", date(2026, 11, 21), "tushlikka 60 ming, hammasi kecha")]),
    # each part keeps its own day
    ("kecha taksi 40 ming, bugun tushlik 60 ming",
     [(40_000, "expense", date(2026, 11, 21), "kecha taksi 40 ming"),
      (60_000, "expense", TODAY, "bugun tushlik 60 ming")]),
    # income verb at the end -> both income; income first, then an expense -> mixed
    ("akamdan 500 ming va opamdan 300 ming keldi",
     [(500_000, "income", TODAY, "akamdan 500 ming"),
      (300_000, "income", TODAY, "opamdan 300 ming keldi")]),
    ("maosh oldim 5 million, taksiga 40 ming",
     [(5_000_000, "income", TODAY, "maosh oldim 5 million"),
      (40_000, "expense", TODAY, "taksiga 40 ming")]),
    ("12 mayda kino 80 ming keyin kafe 120 ming; non 5000",
     [(80_000, "expense", date(2026, 5, 12), "12 mayda kino 80 ming"),
      (120_000, "expense", date(2026, 5, 12), "kafe 120 ming"),
      (5_000, "expense", date(2026, 5, 12), "non 5000")]),
    ("o'n besh ming so'mga taksi hamda yigirma ming so'mga tushlik",
     [(15_000, "expense", TODAY, "o'n besh ming so'mga taksi"),
      (20_000, "expense", TODAY, "yigirma ming so'mga tushlik")]),
])
def test_several_transactions_in_one_message(text, expected):
    assert _short(parse_entries(text, TODAY)) == expected


@pytest.mark.parametrize("text, amount", [
    ("non va sut 20 ming", 20_000),               # one purchase of two things
    ("20 ming so'mga non va sut", 20_000),
    ("1,5 million telefon", 1_500_000),           # a comma inside a number
    ("kecha, 40 ming so'm dorixona", 40_000),
    ("o'n besh ming so'mga taksida bordim", 15_000),
])
def test_one_transaction_stays_one(text, amount):
    entries = parse_entries(text, TODAY)
    assert len(entries) == 1 and entries[0].amount == amount and entries[0].text == text


def test_a_bad_part_is_reported_not_dropped():
    bad, good = parse_entries("10 dollar va 50 ming so'm", TODAY)
    assert not bad.ok and "so'm" in bad.message and bad.text == "10 dollar"
    assert good.ok and good.amount == 50_000


def test_no_amount_anywhere():
    (e,) = parse_entries("salom va xayr", TODAY)
    assert not e.ok and e.text == "salom va xayr"


def test_a_counted_purchase_without_a_price_stays_separate():
    # voice: "flour 1 kg (no price), and water for 5,000" -> water saved, flour reported
    es = parse_entries("Xo'p, 1 kg un oldim, va 5,000 ga suv.", TODAY)
    assert [e.ok for e in es] == [False, True]
    assert es[1].amount == 5_000 and es[1].text.startswith("5,000 ga suv")
    es = parse_entries("uchta non oldim va suvga 5 ming", TODAY)
    assert [e.ok for e in es] == [False, True] and es[1].amount == 5_000


@pytest.mark.parametrize("text", [
    "1 kg un oldim, 20 ming",              # a bare price belongs to the purchase before it
    "non oldim, 20 ming",                  # nothing counted: one purchase
    "non va sut 20 ming",
    "bozorga bordim, olmaga 20 ming",      # just a story, not a purchase
    "1 kg un oldim, jami 20 000 so'm",
])
def test_unpriced_parts_still_merge_otherwise(text):
    es = parse_entries(text, TODAY)
    assert len(es) == 1 and es[0].ok and es[0].amount == 20_000
