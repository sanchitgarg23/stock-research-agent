from datetime import datetime
from pydantic import BaseModel, Field


class Facts(BaseModel):
    """Numbers from the data source. None means not available."""
    symbol: str
    name: str
    currency: str | None = None
    sector: str | None = None
    price: float | None = None
    change_1y_pct: float | None = None
    high_52w: float | None = None
    low_52w: float | None = None
    market_cap: float | None = None
    pe: float | None = None
    revenue_growth_pct: float | None = None
    profit_margin_pct: float | None = None
    debt_to_equity: float | None = None
    fetched_at: datetime


class Explanation(BaseModel):
    overview: str = Field(description="Two simple sentences about the company")
    strengths: list[str] = Field(default_factory=list, description="At most 3")
    risks: list[str] = Field(default_factory=list, description="At most 3")
    check_next: list[str] = Field(default_factory=list, description="At most 3")


class NewsItem(BaseModel):
    title: str
    url: str
    publisher: str | None = None
    published: datetime | None = None
    summary: str | None = None


class NewsPoint(BaseModel):
    text: str = Field(description="One simple sentence about what happened")
    sources: list[int] = Field(description="Numbers of the headlines this point comes from")


class NewsSummary(BaseModel):
    points: list[NewsPoint] = Field(
        default_factory=list, description="At most 4. Empty if no headline is about the company"
    )


class Comparison(BaseModel):
    overview: str = Field(description="Two simple sentences on how the companies differ")
    differences: list[str] = Field(default_factory=list, description="At most 3")
    check_next: list[str] = Field(default_factory=list, description="At most 3")


class YearResult(BaseModel):
    """One financial year. None means not available."""
    year_end: str
    revenue: float | None = None
    net_profit: float | None = None
    total_debt: float | None = None
    free_cash_flow: float | None = None


class Match(BaseModel):
    """One company found by name."""
    symbol: str
    name: str
    exchange: str
