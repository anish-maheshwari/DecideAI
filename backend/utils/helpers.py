import json
import re
import time
from typing import Any, Dict


def sse_event(step: str, status: str, data: Dict[str, Any]) -> str:
    """Format a server-sent event line."""
    payload = json.dumps({"step": step, "status": status, "data": data})
    return f"data: {payload}\n\n"


def format_currency(amount: float, currency: str = "INR") -> str:
    """Return human-readable currency string."""
    if currency == "INR":
        if amount >= 100_000:
            return f"₹{amount/100_000:.1f}L"
        if amount >= 1_000:
            return f"₹{amount/1_000:.0f}K"
        return f"₹{amount:.0f}"
    return f"{currency} {amount:,.0f}"


def extract_price_from_text(text: str) -> float | None:
    """
    Extract the first price-like number from a string.
    Handles: ₹65,990  Rs.5000  70k  1 lakh  $200
    """
    # Normalize
    t = text.lower().replace(",", "")

    # ₹ / Rs / INR patterns
    m = re.search(r"(?:₹|rs\.?|inr)\s*(\d+(?:\.\d+)?)\s*(k|lakh|lac|l\b)?", t)
    if m:
        return _apply_multiplier(float(m.group(1)), m.group(2))

    # $ / £ / € patterns
    m = re.search(r"[$£€]\s*(\d+(?:\.\d+)?)\s*(k)?", t)
    if m:
        return _apply_multiplier(float(m.group(1)), m.group(2))

    # Bare number + unit
    m = re.search(r"(\d+(?:\.\d+)?)\s*(k|lakh|lac)\b", t)
    if m:
        return _apply_multiplier(float(m.group(1)), m.group(2))

    return None


def _apply_multiplier(value: float, unit: str | None) -> float:
    if not unit:
        return value
    u = unit.lower()
    if u == "k":
        return value * 1_000
    if u in ("lakh", "lac", "l"):
        return value * 100_000
    return value


def clean_product_name(raw: str) -> str:
    """Strip list prefixes, pipe separators, and trailing noise from product names."""
    # Remove leading numbering: "1. ", "1) ", "#1 "
    raw = re.sub(r"^\s*[#\d]+[.)]\s*", "", raw)
    # Take text before " | " or " - " (usually site name after)
    raw = re.split(r"\s[\|\-–]\s", raw)[0]
    # Remove trailing parenthetical
    raw = re.sub(r"\s*\(.*?\)\s*$", "", raw)
    return raw.strip()


def timer_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)
