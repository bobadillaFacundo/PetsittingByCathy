from datetime import date as DateOnly, datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


EXPENSE_CATEGORIES = (
    "desparasitacion_interna",
    "desparasitacion_externa",
    "veterinario",
    "guarderia",
    "comida",
    "supermercado",
    "personal",
    "agua",
    "luz",
    "corta_pasto",
    "arreglos",
    "otros",
)


class ExpenseCreate(BaseModel):
    date: DateOnly
    category: str
    amount: float = Field(gt=0)
    notes: Optional[str] = None
    animal_id: Optional[int] = None


class ExpenseUpdate(BaseModel):
    # DateOnly evita que el campo `date` tape el tipo datetime.date.
    date: Optional[DateOnly] = None
    category: Optional[str] = None
    amount: Optional[float] = Field(default=None, gt=0)
    notes: Optional[str] = None
    animal_id: Optional[int] = None


class ExpenseResponse(BaseModel):
    id: int
    date: DateOnly
    category: str
    amount: float
    notes: Optional[str] = None
    animal_id: Optional[int] = None
    animal_name: Optional[str] = None
    created_by: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class CategoryTotal(BaseModel):
    category: str
    total: float
    percent: float
    count: int


class ExpenseSummaryResponse(BaseModel):
    year: int
    month: int
    total: float
    count: int
    by_category: List[CategoryTotal]
    previous_month_total: float
    delta_percent: Optional[float] = None
    daily_average: float
    projected_month_total: Optional[float] = None
    top_category: Optional[str] = None
    insight: str


class MonthlyTrendPoint(BaseModel):
    year: int
    month: int
    label: str
    total: float
    by_category: Dict[str, float]


class ExpenseTrendsResponse(BaseModel):
    months: int
    series: List[MonthlyTrendPoint]
    average_monthly: float
    year_pace_estimate: Optional[float] = None
    insight: str
