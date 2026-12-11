"""Turn one typed Uzbek sentence into a transaction draft (team-built rules).

    "o'n besh ming so'mga taksida bordim"        -> 15 000 UZS, expense, today
    "12 mayda maosh oldim 5 million"             -> 5 000 000 UZS, income, 12 May
    "kecha bir yarim million so'mga telefon"     -> 1 500 000 UZS, expense, yesterday

parse_entries() also splits a message with several transactions:
    "taksiga 40 ming va tushlikka 60 ming ketdi" -> 40 000 + 60 000

Used for free text typed in the bot or the dashboard. Amounts can be digits ("40 000",
"1,5 mln") or number words ("qirq ming"). The category is not decided here: the service
sends the sentence to the categorizer model.
"""
import re
from dataclasses import dataclass
from datetime import date, timedelta

NO_AMOUNT_MESSAGE = (
    "Kechirasiz, xarajat yoki kirim summasini aniqlay olmadim.\n"
    "Iltimos, summani ham yozing (masalan: taksiga 15 ming so'm)."
)
FOREIGN_CURRENCY_MESSAGE = (
    "Hozircha faqat so'mdagi summalar qo'llab-quvvatlanadi. "
    "Iltimos, summani so'mda yozing."
)

UNITS = {"nol": 0, "bir": 1, "ikki": 2, "uch": 3, "to'rt": 4, "besh": 5,
         "olti": 6, "yetti": 7, "sakkiz": 8, "to'qqiz": 9, "toqqiz": 9, "to'qiz": 9}
TENS = {"o'n": 10, "on": 10, "yigirma": 20, "o'ttiz": 30, "ottiz": 30, "qirq": 40,
        "ellik": 50, "oltmish": 60, "yetmish": 70, "sakson": 80, "to'qson": 90, "toqson": 90}
SCALES = {"yuz": 100, "ming": 1_000, "million": 1_000_000, "mln": 1_000_000,
          "milliard": 1_000_000_000, "mlrd": 1_000_000_000}
HALF = "yarim"
NUMBER_WORDS = {**UNITS, **TENS, **SCALES}
# ordinary words that look like number + suffix ("birga" = together)
NOT_NUMBERS = {"birga", "birda", "biroz", "onda", "onga", "uchun", "yuzi", "yuzim"}

# Uzbek suffixes that can follow a number or a currency word:
# "mingga", "ellikka", "uchta", "so'mlik", "mingdan"
SUFFIXES = ("", "ga", "ka", "qa", "ta", "tasi", "dan", "ni", "ning", "lik", "lab", "da", "gacha")
ORDINAL = ("inchi", "nchi")

UZS_WORDS = ("so'm", "som", "sum", "сум", "uzs")
FOREIGN_WORDS = ("dollar", "usd", "$", "yevro", "evro", "euro", "eur", "rubl", "rub", "рубл")

MONTHS = {"yanvar": 1, "fevral": 2, "mart": 3, "aprel": 4, "may": 5, "iyun": 6, "iyul": 7,
          "avgust": 8, "sentabr": 9, "sentyabr": 9, "oktabr": 10, "oktyabr": 10,
          "noyabr": 11, "dekabr": 12}
MONTH_SUFFIXES = ("", "da", "ga", "ning", "dagi", "ni", "oyi", "oyida", "oyining")

# Income: salary, bonus, money that came in. Everything else is an expense.
# "tushdi"/"keldi" only as whole words: "taksiga tushdim" (I took a taxi) is an expense.
INCOME_RE = re.compile(
    r"\b(maosh\w*|oylik\w*|daromad\w*|kirim\w*|stipendiya\w*|bonus\w*|mukofot\w*|avans\w*"
    r"|premiya\w*|sotdim|tushdi|keldi|qaytarib berdi|qaytarishdi|keshbek\w*|cashback\w*"
    r"|зарплат\w*|доход\w*|преми\w*|бонус\w*|кэшбэк\w*|кешбэк\w*|получил\w*"
    r"|earn\w*|salary|income|received|freelance\w*)\b")
# "oylik to'lov" = a monthly payment: paying words win over "oylik"
EXPENSE_RE = re.compile(r"\b(to'la\w*|to'lov\w*|tola\w*|tolov\w*|sotib|xarid\w*|sarf\w*)\b")

_APOSTROPHES = re.compile(r"[ʻʼ’‘`´′]")


@dataclass
class ParsedEntry:
    text: str
    ok: bool
    message: str | None
    amount: float | None
    currency: str | None
    type: str
    date: date
    date_given: bool = False   # the sentence names a day ("kecha", "12 mayda", "bugun")
    type_given: bool = False   # it has an income or expense word ("maosh", "to'ladim")


def normalize(text: str) -> str:
    t = _APOSTROPHES.sub("'", text.lower())
    for _ in range(3):  # "1 500 000", "40,000", "1.500.000" -> "1500000"
        t = re.sub(r"(?<=\d)[  ,.](?=\d{3}\b)", "", t)
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)      # "1,5" -> "1.5"
    t = re.sub(r"(\d)-(?=[a-z])", r"\1 ", t)   # "12-may" -> "12 may"
    t = re.sub(r"(\d)([a-z'])", r"\1 \2", t)   # "15ming" -> "15 ming"
    return re.sub(r"[^\w'$./\s]", " ", t)


def _strip(word: str, stems, suffixes=SUFFIXES) -> str | None:
    """Return the stem if `word` is stem + one known suffix, else None."""
    for stem in sorted(stems, key=len, reverse=True):
        if not word.startswith(stem):
            continue
        rest = word[len(stem):]
        # "ellikka", "yuzta" and the doubled consonant in "uchchala"-style forms
        if rest in suffixes or (rest[:1] == stem[-1] and rest[1:] in suffixes and rest[1:]):
            return stem
    return None


def _ordinal_stem(tok: str) -> str | None:
    """"ikkinchi" / "ikkinchida" -> "ikki"; None if not an ordinal number."""
    for suf in ("da", "ga", "si", ""):
        if suf and not tok.endswith(suf):
            continue
        base = tok[: len(tok) - len(suf)]
        for o in ORDINAL:
            if base.endswith(o):
                w = base[: -len(o)]
                for cand in (w, w + "i"):  # "oltinchi" -> "olt" -> "olti"
                    if cand in NUMBER_WORDS:
                        return cand
    return None


def _number_token(tok: str):
    """(kind, value, ordinal, counted) for one token, or None if it is not a number."""
    if re.fullmatch(r"\d+(\.\d+)?", tok):
        return "digit", float(tok), False, False
    if tok == HALF:
        return "half", 0.5, False, False
    if tok in NOT_NUMBERS:
        return None
    stem = _ordinal_stem(tok)
    if stem is not None:
        return ("scale" if stem in SCALES else "word"), NUMBER_WORDS[stem], True, False
    stem = _strip(tok, NUMBER_WORDS)
    if stem is None:
        return None
    counted = tok[len(stem):].lstrip(stem[-1]).startswith("ta")  # "uchta" = three pieces
    return ("scale" if stem in SCALES else "word"), NUMBER_WORDS[stem], False, counted


@dataclass
class _Num:
    value: float
    start: int
    end: int            # index after the last token
    has_scale: bool
    ordinal: bool
    counted: bool


def _numbers(tokens: list[str]) -> list[_Num]:
    """Group neighbouring number tokens: "ikki yuz ellik ming" -> 250000."""
    out, i = [], 0
    while i < len(tokens):
        if _number_token(tokens[i]) is None:
            i += 1
            continue
        start, total, current = i, 0.0, 0.0
        has_scale = ordinal = counted = False
        while i < len(tokens):
            info = _number_token(tokens[i])
            if info is None:
                break
            kind, value, is_ord, is_count = info
            if kind == "scale":
                has_scale = True
                if value == 100:
                    current = (current or 1) * 100
                else:
                    total += (current or 1) * value
                    current = 0.0
            else:
                current += value
            ordinal, counted = ordinal or is_ord, counted or is_count
            i += 1
            if is_ord or is_count:  # an ordinal or "uchta" ends the number
                break
        out.append(_Num(total + current, start, i, has_scale, ordinal, counted))
    return out


def _month_at(tokens: list[str], i: int) -> int | None:
    if i < len(tokens):
        stem = _strip(tokens[i], MONTHS, MONTH_SUFFIXES)
        if stem:
            return MONTHS[stem]
    return None


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _not_future(y: int, m: int, d: int, today: date) -> date | None:
    """A date without a year that would be in the future means last year."""
    found = _safe_date(y, m, d)
    if found and found > today:
        found = _safe_date(y - 1, m, d)
    return found


def _parse_date(text: str, tokens: list[str], nums: list[_Num],
                today: date) -> tuple[date | None, set[int]]:
    """Return (date, or None if no day is named; indexes of the number groups that
    belong to the date)."""
    used: set[int] = set()
    # 12.05.2026 / 12.05 / 12/05 (but not "1.5 million")
    m = re.search(r"\b(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?\b(?!\s*(ming|million|mln|so'm|som))",
                  text)
    if m:
        day, month = int(m.group(1)), int(m.group(2))
        if m.group(3):
            year = int(m.group(3))
            found = _safe_date(year + 2000 if year < 100 else year, month, day)
        else:
            found = _not_future(today.year, month, day, today)
        if found:
            used |= {k for k, n in enumerate(nums) if tokens[n.start].startswith(m.group(1))}
            return found, used
    for k, n in enumerate(nums):
        month = _month_at(tokens, n.end)
        if month and not n.has_scale and n.value == int(n.value) and 1 <= n.value <= 31:
            used.add(k)
            nxt = nums[k + 1] if k + 1 < len(nums) else None
            if nxt and nxt.start == n.end + 1 and 2000 <= nxt.value <= 2100:  # "12 may 2026"
                used.add(k + 1)
                found = _safe_date(int(nxt.value), month, int(n.value))
            else:
                found = _not_future(today.year, month, int(n.value), today)
            if found:
                return found, used
    for i in range(len(tokens)):  # a month alone: "mayda" -> 1 May
        month = _month_at(tokens, i)
        if month:
            return _not_future(today.year, month, 1, today) or today, used
    joined = " ".join(tokens)
    if re.search(r"\b(o'tgan kuni|oldingi kuni|avvalgi kuni|позавчера)\b", joined):
        return today - timedelta(days=2), used
    if re.search(r"\b(kecha|kechagi|вчера)\b", joined):
        return today - timedelta(days=1), used
    if re.search(r"\b(bugun|bugungi|сегодня)\b", joined):
        return today, used
    return None, used


def _currency_after(tokens: list[str], end: int) -> str | None:
    for tok in tokens[end:end + 2]:
        if _strip(tok, UZS_WORDS):
            return "UZS"
        if _strip(tok, FOREIGN_WORDS):
            return "FOREIGN"
    return None


def parse_entry(text: str, today: date) -> ParsedEntry:
    """Amount, type (income/expense) and date from one sentence.

    `today` is the reference day for "bugun"/"kecha" and for dates without a year.
    """
    clean = normalize(text)
    tokens = clean.replace("$", " $ ").split()
    nums = _numbers(tokens)
    found, date_nums = _parse_date(clean, tokens, nums, today)
    when = found or today
    income_word, expense_word = INCOME_RE.search(clean), EXPENSE_RE.search(clean)
    tx_type = "income" if income_word and not expense_word else "expense"
    given = {"date_given": found is not None, "type_given": bool(income_word or expense_word)}

    has_foreign = any(_strip(t, FOREIGN_WORDS) for t in tokens)
    candidates = []
    for k, n in enumerate(nums):
        if k in date_nums or n.ordinal or n.counted or n.value <= 0:
            continue
        cur = _currency_after(tokens, n.end)
        if cur is None and not n.has_scale and 2000 <= n.value <= 2100:
            continue  # a year, not money
        # with a currency word any value counts; without one, only realistic amounts
        if cur or n.value >= 1000:
            candidates.append((cur is not None, n.has_scale, n.value, cur))
    if not candidates:
        msg = FOREIGN_CURRENCY_MESSAGE if has_foreign else NO_AMOUNT_MESSAGE
        return ParsedEntry(text, False, msg, None, None, tx_type, when, **given)
    _, _, value, cur = max(candidates)
    if cur == "FOREIGN" or (cur is None and has_foreign):
        return ParsedEntry(text, False, FOREIGN_CURRENCY_MESSAGE, None, None, tx_type, when,
                           **given)
    return ParsedEntry(text, True, None, round(value, 2), "UZS", tx_type, when, **given)


# Where one message can hold several transactions: "va", "hamda", "keyin", "so'ng",
# ";", a new line, or a comma that is not inside a number ("1,5 million", "40,000").
_SPLIT_RE = re.compile(r"\s*(?:[;\n]|,(?!\d)|\b(?:va|hamda|keyin|so['ʻʼ’‘`]ng|и)\b)\s*",
                       re.IGNORECASE)


def _has_amount(e: ParsedEntry) -> bool:
    return e.ok or e.message == FOREIGN_CURRENCY_MESSAGE


# "1 kg un oldim": a whole statement (its own verb) about a counted purchase, price not said
_STATEMENT_RE = re.compile(r"\w(?:dim|dik)\b[\s.!?]*$", re.IGNORECASE)
_PRICE_FILLERS = {"hammasi", "jami", "jamisi", "umumiy"}


def _words(part: str) -> list[str]:
    return re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", _APOSTROPHES.sub("'", part.lower()))


def _bare_price(part: str) -> bool:
    """Only a price ("20 ming", "jami 20 000 so'm"): it belongs to the purchase before it."""
    return all(_strip(w, NUMBER_WORDS) is not None or _strip(w, UZS_WORDS) is not None
               or w in _PRICE_FILLERS for w in _words(part))


def _unpriced_purchase(part: str, nxt: str) -> bool:
    """'1 kg un oldim' before '5,000 ga suv': a purchase of its own whose price is missing,
    not the first half of 'non va sut 20 ming' or of 'non oldim, 20 ming'."""
    counted = bool(re.search(r"\d", part)) or any(_strip(w, NUMBER_WORDS) is not None
                                                   for w in _words(part))
    return bool(nxt) and counted and bool(_STATEMENT_RE.search(part)) and not _bare_price(nxt)


def parse_entries(text: str, today: date) -> list[ParsedEntry]:
    """One entry per transaction in the message (usually just one).

    "taksiga 40 ming va tushlikka 60 ming ketdi" -> [40 000 taxi, 60 000 lunch]
    A part without an amount belongs to the next one ("non va sut 20 ming" is one
    purchase), or to the previous one at the end of the message. The exception is a
    counted purchase with its own verb ("1 kg un oldim, va 5,000 ga suv"): it stays a
    separate entry without an amount, so the user is told its price is missing.
    A part without its own day or income/expense word takes it from the others: in
    "kecha taksiga 40 ming, tushlikka 60 ming" both were yesterday, and in
    "akamdan 500 ming va opamdan 300 ming keldi" both are income (the verb comes last).
    """
    cuts = [0]
    for m in _SPLIT_RE.finditer(text):
        cuts += [m.start(), m.end()]
    cuts.append(len(text))
    spans = [(cuts[i], cuts[i + 1]) for i in range(0, len(cuts), 2)
             if text[cuts[i]:cuts[i + 1]].strip()]

    groups: list[list[int]] = []   # [start, end] of each transaction in `text`
    pending: int | None = None     # start of parts without an amount, waiting for the next
    for i, (a, b) in enumerate(spans):
        if not _has_amount(parse_entry(text[a:b], today)):
            nxt = text[spans[i + 1][0]:spans[i + 1][1]] if i + 1 < len(spans) else ""
            if _unpriced_purchase(text[a:b], nxt):
                groups.append([a if pending is None else pending, b])
                pending = None
                continue
            pending = a if pending is None else pending
            continue
        groups.append([a if pending is None else pending, b])
        pending = None
    if len(groups) < 2:
        return [parse_entry(text, today)]
    if pending is not None:  # trailing words without an amount: "..., hammasi kecha"
        groups[-1][1] = len(text)

    entries = [parse_entry(text[a:b].strip(" ,;\n"), today) for a, b in groups]
    dated = [i for i, e in enumerate(entries) if e.date_given]
    typed = [i for i, e in enumerate(entries) if e.type_given]
    for i, e in enumerate(entries):
        if not e.date_given and dated:  # the last day named before it, else the first after
            before = [j for j in dated if j < i]
            e.date = entries[before[-1] if before else dated[0]].date
        later = [j for j in typed if j > i]
        if not e.type_given and later:  # Uzbek puts the shared verb at the end
            e.type = entries[later[0]].type
    return entries
