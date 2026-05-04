"""
Decision Engine
===============
Scores and ranks products against the extracted constraints.
100% rule-based math — the LLM never touches this.

Scoring breakdown (total = 100):
  budget_fit      : 0-40   — how well price fits budget
  relevance       : 0-30   — category + keyword match
  source_quality  : 0-20   — # sources, domain reputation
  consistency     : 0-10   — mention count across queries
"""

import logging
import re
from typing import List, Optional

from ..models import Constraint, Product, ScoredProduct

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain reputation scores (0-10)
# ---------------------------------------------------------------------------

DOMAIN_SCORES: dict[str, int] = {
    "amazon.in": 9, "amazon.com": 9,
    "flipkart.com": 9,
    "gsmarena.com": 8,
    "notebookcheck.net": 8,
    "digit.in": 7,
    "91mobiles.com": 7,
    "gadgets360.com": 7,
    "techradar.com": 8,
    "rtings.com": 9,
    "tomsguide.com": 7,
    "ndtvgadgets.com": 6,
    "smartprix.com": 7,
    "mysmartprice.com": 7,
    "reddit.com": 5,
    "youtube.com": 5,
}


def _domain_score(url: str) -> int:
    for domain, score in DOMAIN_SCORES.items():
        if domain in url:
            return score
    return 4  # unknown domain


# ---------------------------------------------------------------------------
# Individual score components
# ---------------------------------------------------------------------------

def _score_budget_fit(price: Optional[float], constraint: Constraint) -> tuple[float, bool]:
    """
    Returns (score 0-40, within_budget).
    If no budget set, return neutral 20.
    If no price found, return neutral 20.
    """
    if not constraint.budget:
        return 20.0, True
    if price is None:
        return 15.0, False   # can't verify → slight penalty

    budget = constraint.budget
    ratio = price / budget

    if constraint.budget_type == "around":
        budget_min, budget_max = budget * 0.8, budget * 1.2
    else:  # "upper"
        budget_min, budget_max = 0, budget

    within = budget_min <= price <= budget_max

    if within:
        # Higher score the closer to budget (value for money)
        proximity = 1 - abs(price - budget * 0.85) / budget
        score = 25 + proximity * 15
    elif ratio <= 1.10:   # slightly over (≤10%)
        score = 20.0
    elif ratio <= 1.20:   # 10-20% over
        score = 12.0
    elif ratio <= 1.35:   # 20-35% over
        score = 6.0
    else:                 # way over budget
        score = 0.0

    return round(min(score, 40.0), 2), within


def _score_relevance(product: Product, constraint: Constraint) -> float:
    """Score 0-30: measures how relevant the product is to the query."""
    score = 15.0   # base

    text = f"{product.name} {' '.join(product.features)}".lower()

    # Category match
    if constraint.category:
        from .data_structurer import BRANDS_BY_CATEGORY
        cat_brands = BRANDS_BY_CATEGORY.get(constraint.category, [])
        if any(b.lower() in text for b in cat_brands):
            score += 5.0

    # Feature keywords from query
    matched_keywords = sum(1 for kw in constraint.keywords if kw in text)
    score += min(matched_keywords * 2.5, 7.5)

    # Feature richness (more specs mentioned = better signal)
    feature_bonus = min(len(product.features) * 0.75, 7.5)
    score += feature_bonus

    return round(min(score, 30.0), 2)


def _score_source_quality(product: Product) -> float:
    """Score 0-20: based on domain reputation and number of unique sources."""
    if not product.sources:
        return 5.0

    avg_domain = sum(_domain_score(u) for u in product.sources) / len(product.sources)
    count_bonus = min((len(product.sources) - 1) * 2, 10)

    raw = (avg_domain / 10) * 10 + count_bonus
    return round(min(raw, 20.0), 2)


def _score_consistency(product: Product) -> float:
    """Score 0-10: how many times this product appeared across search results."""
    return round(min(product.mention_count * 2.5, 10.0), 2)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

class DecisionEngine:
    """
    Ranks products using a deterministic weighted scoring model.
    The LLM has ZERO involvement in ranking decisions.
    """

    def rank(
        self,
        products: List[Product],
        constraint: Constraint,
        top_n: int = 5,
    ) -> List[ScoredProduct]:
        if not products:
            return []

        scored: List[ScoredProduct] = []
        for product in products:
            budget_score, within_budget = _score_budget_fit(product.estimated_price, constraint)
            relevance_score = _score_relevance(product, constraint)
            source_score = _score_source_quality(product)
            consistency_score = _score_consistency(product)

            total = budget_score + relevance_score + source_score + consistency_score

            scored.append(ScoredProduct(
                product=product,
                scores={
                    "budget_fit": budget_score,
                    "relevance": relevance_score,
                    "source_quality": source_score,
                    "consistency": consistency_score,
                },
                total_score=round(total, 2),
                within_budget=within_budget,
                rank=0,  # set after sort
            ))

        # Sort: within-budget first, then by total score
        scored.sort(key=lambda s: (not s.within_budget, -s.total_score))

        for i, s in enumerate(scored):
            s.rank = i + 1

        logger.info("Ranked %d products; top: %s (%.1f)", len(scored), scored[0].product.name, scored[0].total_score)
        return scored[:top_n]
