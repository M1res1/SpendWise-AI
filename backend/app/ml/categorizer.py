"""Transaction category from its description.

Uses Ulugbek's fine-tuned categorize(text) -> str from
models/categorizer/categorize.py when available, otherwise keyword rules.
"""
import logging
import re
from functools import lru_cache

from app.core.config import CATEGORIZER_MODULE, CATEGORY_NAMES
from app.ml.loader import load_function

log = logging.getLogger("spendwise.ml.categorizer")

# Checked top to bottom: the first match wins. Lower-case, Uzbek + Russian.
KEYWORD_RULES: list[tuple[str, list[str]]] = [
    ("transfer", ["o'tkazma", "otkazma", "перевод", "p2p", "karta-karta", "на карту"]),
    ("bills", ["kommunal", "коммунал", "internet", "интернет", "mobil aloqa", "пополнение",
               "ucell", "beeline", "mobiuz", "uzmobile", "uztelecom", "sarkor", "tas-ix"]),
    ("transport", ["metro", "метро", "avtobus", "автобус", "taksi", "такси", "yandex go",
                   "mytaxi", "indrive", "millennium", "benzin", "бензин", "azs", "азс",
                   "заправк", "metan", "метан", "uzpetrol", "yo'l haqi", "проезд"]),
    ("food", ["korzinka", "makro", "havas", "bi-bi", "carrefour", "lavash", "bellissimo",
              "les ailes", "safia", "plov", "somsa", "tezkor", "express24", "yandex eats",
              "evos", "max way", "kfc", "burger", "bon!", "coffee", "starbucks", "kofe",
              "кофе", "oziq-ovqat", "продукт", "tushlik", "обед", "kechki ovqat", "ужин",
              "фастфуд", "fast food", "restoran", "ресторан", "kafe", "кафе"]),
    ("health", ["dorixona", "аптек", "dori", "лекарств", "klinika", "клиник", "shifo",
                "pharm", "tahlil", "анализ", "shifokor", "врач"]),
    ("education", ["kurs", "курс", "kitob", "книг", "ielts", "udemy", "coursera",
                   "najot", "o'qish", "обучен", "library"]),
    ("entertainment", ["cinema", "kino", "кино", "netflix", "spotify", "steam",
                       "playstation", "bowling", "obuna", "подписк", "chipta", "билет",
                       "city park"]),
    ("shopping", ["uzum market", "wildberries", "waikiki", "zara", "koton", "mango",
                  "bozor", "asaxiy", "ozon", "kiyim", "одежд", "hozmag", "olcha", "texnika",
                  "техник", "mediapark", "texnomart", "xarid", "покупк", "заказ",
                  "buyurtma", "market"]),
]


def keyword_categorize(text: str) -> str:
    t = text.lower()
    for category, words in KEYWORD_RULES:
        if any(w in t for w in words):
            return category
    return "other"


@lru_cache(maxsize=1)
def _model_fn():
    # Prefer categorize_batch(): it raises on errors, while Ulugbek's categorize()
    # hides them and answers "other". Raising lets us fall back to keyword rules.
    batch = load_function(CATEGORIZER_MODULE, "categorize_batch")
    if batch is not None:
        return lambda text: batch([text])[0]
    return load_function(CATEGORIZER_MODULE, "categorize")


def active_model() -> str:
    return "llm" if _model_fn() is not None else "keywords"


def warm_up() -> None:
    """Load the model now (10-20 s, ~3 GB download the first time), so the first
    real request is fast. Called in a background thread when the API starts."""
    fn = _model_fn()
    if fn is None:
        return
    try:
        log.info("warming up categorizer...")
        log.info("categorizer ready: %r -> %s", "Korzinka non sut", fn("Korzinka non sut"))
    except Exception:
        log.exception("categorizer warm-up failed; requests will use keyword rules")


def categorize(text: str) -> str:
    """Return one of CATEGORY_NAMES for a transaction description."""
    fn = _model_fn()
    if fn is not None:
        try:
            label = re.sub(r"[^a-z]", "", str(fn(text)).lower())
            if label in CATEGORY_NAMES:
                return label
            log.warning("categorize() returned unknown label %r, using keywords", label)
        except Exception:
            log.exception("categorize() failed, using keywords")
    return keyword_categorize(text)


def categorize_tx(text: str, tx_type: str) -> str:
    """Category for a transaction of this type. The model was trained on expenses, so for
    income it only tells a transfer from a person apart; salary and the rest are "other"
    (the same rule as the demo data)."""
    name = categorize(text)
    return name if tx_type == "expense" or name == "transfer" else "other"
