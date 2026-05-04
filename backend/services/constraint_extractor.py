"""
Constraint Extractor
====================
Pure rule-based, zero LLM. Extracts structured constraints from a raw query string.

Extracts: budget, category, user_type, intent, keywords.
"""

import re
from typing import Optional, List, Tuple
from ..models import Constraint


# ---------------------------------------------------------------------------
# Lookup tables
# ---------------------------------------------------------------------------

CATEGORY_MAP: dict[str, list[str]] = {
    "laptop":       ["laptop", "notebook", "macbook", "chromebook", "ultrabook"],
    "mobile":       ["phone", "mobile", "smartphone", "iphone", "android", "flagship"],
    "headphones":   ["headphone", "earphone", "earbud", "airpod", "headset", "iem"],
    "camera":       ["camera", "dslr", "mirrorless", "gopro", "action cam"],
    "tablet":       ["tablet", "ipad", "tab"],
    "tv":           ["tv", "television", "smart tv", "oled", "qled", "led tv"],
    "watch":        ["watch", "smartwatch", "fitness band", "wearable"],
    "speaker":      ["speaker", "bluetooth speaker", "soundbar", "home theatre"],
    "keyboard":     ["keyboard", "mechanical keyboard"],
    "mouse":        ["mouse", "gaming mouse", "trackpad"],
    "monitor":      ["monitor", "display", "screen"],
    "gaming":       ["gaming console", "ps5", "xbox", "nintendo", "game console"],
    "book":         ["book", "novel", "ebook", "textbook"],
    "clothing":     ["shirt", "dress", "clothes", "saree", "kurta", "fashion"],
    "bag":          ["bag", "backpack", "handbag", "luggage", "suitcase"],
    "perfume":      ["perfume", "cologne", "deodorant", "fragrance"],
    "gift":         ["gift", "present"],           # generic — needs secondary inference
}

USER_TYPE_PATTERNS: list[Tuple[str, str]] = [
    # (regex, user_type_label)
    (r"age[d]?\s+(?:5[5-9]|[6-9]\d)",          "elderly"),
    (r"\b(?:senior|grandfather|grandmother|grandpa|grandma|old\s+(?:man|woman))\b", "elderly"),
    (r"\bfather\b|\bdad\b",                       "adult_male"),
    (r"\bmother\b|\bmom\b|\bmum\b",               "adult_female"),
    (r"\bstudent\b|\bcollege\b|\bschool\b|\buniversity\b", "student"),
    (r"\boffice\b|\bwork\b|\bprofessional\b|\bbusiness\b", "professional"),
    (r"\b(?:child|kid|toddler|baby)\b",           "child"),
    (r"\bteen(?:ager)?\b|age[d]?\s+1[5-9]\b",    "teen"),
    (r"\bgamer\b|\bgaming\b",                     "gamer"),
]

INTENT_PATTERNS: list[Tuple[str, str]] = [
    (r"\bgift\b|\bpresent\b|\bbirthday\b|\banniversary\b", "gift"),
    (r"\bfor\s+(?:my\s+)?(?:father|dad|mother|mom|sister|brother|friend|husband|wife|wife|partner|grandp[a-z]+)\b", "gift"),
    (r"\bfor\s+me\b|\bi\s+need\b|\bi\s+want\b|\bmyself\b", "personal"),
    (r"\boffice\s+use\b|\bwork\s+use\b|\bwork\s+from\s+home\b", "office"),
    (r"\bvs\b|\bversus\b|\bcompare\b|\bbetter.*or\b",  "comparison"),
]

# Multipliers for budget parsing
_UNIT_MULT = {"k": 1_000, "lakh": 100_000, "lac": 100_000, "l": 100_000, "cr": 10_000_000, "crore": 10_000_000}


def _parse_number(num_str: str, unit: Optional[str]) -> float:
    value = float(num_str.replace(",", ""))
    if unit:
        value *= _UNIT_MULT.get(unit.lower(), 1)
    return value


def _extract_budget(query: str) -> Tuple[Optional[float], str, str]:
    """
    Returns (amount, currency, budget_type).
    budget_type: 'upper' | 'exact' | 'around'
    """
    q = query.lower()
    currency = "INR"

    # Detect currency symbol
    if "$" in q:
        currency = "USD"
    elif "£" in q:
        currency = "GBP"
    elif "€" in q:
        currency = "EUR"

    budget_type = "exact"
    if re.search(r"\b(?:under|below|less than|within|upto|up to|max(?:imum)?|budget\s+of?)\b", q):
        budget_type = "upper"
    elif re.search(r"\baround\b|\bapprox(?:imately)?\b|\babout\b", q):
        budget_type = "around"

    # Pattern list: (regex, group_num_for_digits, group_num_for_unit)
    patterns = [
        # ₹20K, ₹20,000, Rs 5000
        r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lac|l\b|crore|cr)?",
        # $200, £50
        r"[$£€]\s*([\d,]+(?:\.\d+)?)\s*(k)?",
        # 20K, 1 lakh, 70k
        r"([\d,]+(?:\.\d+)?)\s*(k|lakh|lac|crore|cr)\b",
    ]

    for pat in patterns:
        m = re.search(pat, q)
        if m:
            amount = _parse_number(m.group(1), m.group(2) if m.lastindex and m.lastindex >= 2 else None)
            return amount, currency, budget_type

    return None, currency, budget_type


def _extract_category(query: str) -> Optional[str]:
    q = query.lower()
    for category, keywords in CATEGORY_MAP.items():
        for kw in keywords:
            if kw in q:
                return category
    return None


def _extract_user_type(query: str) -> Optional[str]:
    q = query.lower()
    for pattern, label in USER_TYPE_PATTERNS:
        if re.search(pattern, q):
            return label
    return None


def _extract_intent(query: str) -> Optional[str]:
    q = query.lower()
    for pattern, label in INTENT_PATTERNS:
        if re.search(pattern, q):
            return label
    return None


def _extract_keywords(query: str, category: Optional[str]) -> List[str]:
    """Extract meaningful adjective/feature keywords (slim, fast, waterproof, etc.)."""
    FEATURE_WORDS = {
        "slim", "thin", "light", "lightweight", "fast", "powerful", "durable",
        "waterproof", "portable", "wireless", "long battery", "battery life",
        "coding", "gaming", "video editing", "photo editing", "music", "work",
        "touch", "backlit", "ssd", "4k", "oled", "amoled", "retina",
        "noise cancelling", "noise canceling", "anc",
    }
    q = query.lower()
    found = [kw for kw in FEATURE_WORDS if kw in q]
    return found


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

class ConstraintExtractor:
    """
    Rule-based constraint extraction. No LLM calls.
    All logic is deterministic and explainable.
    """

    def extract(self, query: str) -> Constraint:
        budget, currency, budget_type = _extract_budget(query)
        category = _extract_category(query)
        user_type = _extract_user_type(query)
        intent = _extract_intent(query)
        keywords = _extract_keywords(query, category)

        # If category is 'gift', try to infer secondary category from context
        if category == "gift":
            for cat, kws in CATEGORY_MAP.items():
                if cat == "gift":
                    continue
                for kw in kws:
                    if kw in query.lower():
                        category = cat
                        break

        return Constraint(
            budget=budget,
            budget_currency=currency,
            budget_type=budget_type,
            category=category,
            user_type=user_type,
            intent=intent,
            keywords=keywords,
            raw_query=query,
        )


def expand_queries(constraint: Constraint) -> List[str]:
    """
    Generate 2-3 targeted search queries from extracted constraints.
    More specific queries → better SERPER results → better decisions.
    """
    q = constraint.raw_query
    queries = [q]  # always include original

    # Budget-aware variant
    if constraint.budget and constraint.category:
        from ..utils.helpers import format_currency
        budget_str = format_currency(constraint.budget, constraint.budget_currency)
        queries.append(f"best {constraint.category} {budget_str} India 2025")

    # User-type variant
    if constraint.user_type and constraint.category:
        queries.append(f"best {constraint.category} for {constraint.user_type} India")

    return queries[:3]  # cap at 3
