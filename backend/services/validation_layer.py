"""
Validation Layer
================
Filters out low-quality products before they reach the decision engine.
Enforces hard constraints (budget, completeness).
"""

import logging
from typing import List
from ..models import Product, Constraint

logger = logging.getLogger(__name__)

# Minimum thresholds
MIN_NAME_LENGTH = 5
MAX_NAME_LENGTH = 80
MIN_SOURCES = 0      # allow single-source (weak model, weak data)


def _is_valid(product: Product, constraint: Constraint) -> tuple[bool, str]:
    """Returns (is_valid, reason_if_invalid)."""

    # Name sanity
    if len(product.name) < MIN_NAME_LENGTH:
        return False, "name too short"
    if len(product.name) > MAX_NAME_LENGTH:
        return False, "name too long (likely garbage extraction)"

    # Hard budget upper-limit filter (strict upper = user said "under X")
    if (
        constraint.budget
        and constraint.budget_type == "upper"
        and product.estimated_price
        and product.estimated_price > constraint.budget * 1.35   # allow 35% slack for bad price data
    ):
        return False, f"price ₹{product.estimated_price:,.0f} far exceeds budget"

    # Reject placeholder-looking names
    junk_patterns = [
        "click here", "read more", "buy now", "view all",
        "best buy", "top 10", "top 5", "list of",
    ]
    name_lower = product.name.lower()
    for jp in junk_patterns:
        if jp in name_lower:
            return False, f"name contains junk pattern '{jp}'"

    return True, ""


class ValidationLayer:
    """
    Filters products against extracted constraints.
    Deterministic — no LLM.
    """

    def validate(self, products: List[Product], constraint: Constraint) -> List[Product]:
        valid: List[Product] = []
        removed: List[tuple[str, str]] = []

        for p in products:
            ok, reason = _is_valid(p, constraint)
            if ok:
                valid.append(p)
            else:
                removed.append((p.name, reason))

        if removed:
            logger.info(
                "Validation removed %d products: %s",
                len(removed),
                [(n, r) for n, r in removed[:5]],
            )

        logger.info("Validation: %d → %d products", len(products), len(valid))

        # If all products got filtered (too strict budget), relax and return top 3 by mentions
        if not valid and products:
            logger.warning("All products filtered — relaxing constraints, returning top 3 by mentions")
            return sorted(products, key=lambda p: -p.mention_count)[:3]

        return valid
