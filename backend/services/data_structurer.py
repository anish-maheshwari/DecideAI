"""
Data Structurer
===============
Converts raw SERPER search results into structured Product objects.
Rule-based extraction — no LLM.
"""

import re
import logging
from typing import List, Dict, Optional
from ..models import SearchResult, Product, Constraint
from ..utils.helpers import extract_price_from_text, clean_product_name

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Brand knowledge base (deterministic matching)
# ---------------------------------------------------------------------------

BRANDS_BY_CATEGORY: Dict[str, List[str]] = {
    "laptop":     ["Dell", "HP", "Lenovo", "Apple", "Asus", "Acer", "MSI", "Microsoft", "Samsung", "LG", "Huawei", "Xiaomi", "Realme"],
    "mobile":     ["Samsung", "Apple", "Xiaomi", "OnePlus", "Realme", "Oppo", "Vivo", "Motorola", "Nokia", "Google", "Nothing", "iQOO", "Poco", "Tecno"],
    "headphones": ["Sony", "Bose", "JBL", "Sennheiser", "Audio-Technica", "AKG", "Jabra", "Skullcandy", "Philips", "Boat", "Noise", "OnePlus"],
    "camera":     ["Canon", "Nikon", "Sony", "Fujifilm", "Panasonic", "Olympus", "GoPro", "DJI"],
    "tablet":     ["Apple", "Samsung", "Lenovo", "Microsoft", "Xiaomi", "Realme"],
    "tv":         ["Samsung", "LG", "Sony", "TCL", "Xiaomi", "OnePlus", "Hisense", "Vu"],
    "watch":      ["Apple", "Samsung", "Noise", "Boat", "Amazfit", "Garmin", "Fossil", "Titan", "Fitbit"],
    "speaker":    ["JBL", "Bose", "Sony", "Marshall", "Boat", "Noise", "Ultimate Ears", "Anker"],
    "keyboard":   ["Keychron", "Logitech", "Corsair", "Razer", "HyperX", "Royal Kludge"],
    "mouse":      ["Logitech", "Razer", "Corsair", "SteelSeries", "Asus", "HyperX"],
    "monitor":    ["Dell", "LG", "Samsung", "Asus", "Acer", "BenQ", "ViewSonic"],
    "gaming":     ["Sony", "Microsoft", "Nintendo", "Asus ROG", "MSI"],
}

# Generic fallback brands (electronics)
GENERIC_BRANDS = [
    "Dell", "HP", "Lenovo", "Apple", "Samsung", "Sony", "LG",
    "Xiaomi", "OnePlus", "Realme", "Asus", "JBL", "Bose",
    "Canon", "Nikon", "Motorola", "Nokia", "Google",
]

# Feature signals extracted from text
FEATURE_SIGNALS = [
    r"\b(\d+\s*GB\s*RAM)\b",
    r"\b(\d+\s*GB\s*SSD)\b",
    r"\b(\d+\s*GB\s*storage)\b",
    r"\b(\d+\s*mAh)\b",
    r"\b(\d+W\s*(?:fast\s*)?charging)\b",
    r"\b(\d+(?:\.\d+)?\s*inch(?:es)?)\b",
    r"\b(\d+\s*MP\s*camera)\b",
    r"\b(OLED|AMOLED|IPS|TFT|LCD)\b",
    r"\b(5G|4G|LTE)\b",
    r"\b(Wi-?Fi\s*6(?:E)?)\b",
    r"\b(Bluetooth\s*5\.\d)\b",
    r"\b(Intel\s+\w+|AMD\s+Ryzen\s+\d+|Apple\s+M\d)\b",
    r"\b(i[3579]-\d{4,5}[A-Z]*)\b",
    r"\b(Ryzen\s+[357]\s+\d{4}[A-Z]*)\b",
    r"\b(LPDDR[45][Xx]?)\b",
    r"\b(noise\s+cancel(?:l(?:ing|ed))?)\b",
    r"\b(water(?:proof|resistant))\b",
    r"\b(long\s+battery\s+life|\d+\s*hr(?:s)?\s+battery)\b",
]


def _extract_features(text: str) -> List[str]:
    features: List[str] = []
    for pattern in FEATURE_SIGNALS:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            features.append(m.group(1))
    return features


def _extract_product_names(result: SearchResult, brands: List[str]) -> List[str]:
    """Extract plausible product names from a title + snippet."""
    text = f"{result.title} {result.snippet}"
    names: List[str] = []

    for brand in brands:
        # Pattern: Brand followed by model name (1-4 words/numbers)
        pattern = rf"\b{re.escape(brand)}\s+([A-Za-z0-9][\w\s\-]*?)(?=[,\.;\|]|$)"
        for m in re.finditer(pattern, text):
            raw = f"{brand} {m.group(1).strip()}"
            cleaned = clean_product_name(raw)
            if 4 < len(cleaned) < 60:  # sanity bounds
                names.append(cleaned)

    # De-dup preserving order
    seen: set[str] = set()
    unique: List[str] = []
    for n in names:
        key = n.lower()
        if key not in seen:
            seen.add(key)
            unique.append(n)

    return unique[:3]  # max 3 names per result


def _get_brands(category: Optional[str]) -> List[str]:
    if category and category in BRANDS_BY_CATEGORY:
        return BRANDS_BY_CATEGORY[category]
    return GENERIC_BRANDS


class DataStructurer:
    """
    Converts SERPER SearchResult list → deduplicated Product list.
    Pure rule-based — deterministic and fast.
    """

    def structure(
        self,
        results: List[SearchResult],
        constraint: Constraint,
    ) -> List[Product]:
        brands = _get_brands(constraint.category)
        product_map: Dict[str, Product] = {}

        for result in results:
            names = _extract_product_names(result, brands)
            price = extract_price_from_text(result.snippet)
            features = _extract_features(f"{result.title} {result.snippet}")

            if not names:
                continue

            for name in names:
                key = re.sub(r"\s+", " ", name.lower().strip())

                if key in product_map:
                    # Merge into existing entry
                    p = product_map[key]
                    p.mention_count += 1
                    if result.link and result.link not in p.sources:
                        p.sources.append(result.link)
                    if price and p.estimated_price is None:
                        p.estimated_price = price
                    for f in features:
                        if f not in p.features:
                            p.features.append(f)
                else:
                    product_map[key] = Product(
                        name=name,
                        estimated_price=price,
                        price_raw=f"₹{price:,.0f}" if price else None,
                        features=features,
                        sources=[result.link] if result.link else [],
                        mention_count=1,
                        signals={
                            "position": result.position,
                            "source_type": result.source_type,
                        },
                    )

        # Sort by mention count desc, then position asc
        products = sorted(
            product_map.values(),
            key=lambda p: (-p.mention_count, p.signals.get("position", 99)),
        )

        logger.info("Structured %d products from %d results", len(products), len(results))
        return products
