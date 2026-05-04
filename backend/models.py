from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Dict, Any


class QueryRequest(BaseModel):
    query: str


class Constraint(BaseModel):
    budget: Optional[float] = None
    budget_currency: str = "INR"
    budget_type: str = "upper"       # "upper" | "exact" | "around"
    category: Optional[str] = None
    user_type: Optional[str] = None  # elderly | student | professional | child | gamer
    intent: Optional[str] = None     # gift | personal | office | comparison
    keywords: List[str] = []
    raw_query: str = ""


class SearchResult(BaseModel):
    title: str
    snippet: str
    link: str
    position: int
    source_type: str = "organic"     # organic | shopping | answer_box


class Product(BaseModel):
    name: str
    estimated_price: Optional[float] = None
    price_raw: Optional[str] = None
    features: List[str] = []
    sources: List[str] = []
    mention_count: int = 1
    signals: Dict[str, Any] = {}


class ScoredProduct(BaseModel):
    product: Product
    scores: Dict[str, float]         # budget_fit, relevance, source_quality, consistency
    total_score: float               # 0-100
    within_budget: bool
    rank: int


class Explanation(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    why_best: str
    summary: str
    why_not_others: List[str] = []
    model_used: str = "qwen:1.7b"
    generated_by: str = "llm"        # "llm" | "fallback"


class DecisionResult(BaseModel):
    best_pick: ScoredProduct
    alternatives: List[ScoredProduct]
    explanation: Explanation
    confidence_score: float          # 0-100
    sources: List[str]
    constraints: Constraint
    pipeline_metadata: Dict[str, Any] = {}


class PipelineEvent(BaseModel):
    step: str
    status: str                      # running | done | failed
    data: Dict[str, Any] = {}
