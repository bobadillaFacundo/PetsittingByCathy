from calendar import monthrange
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import extract, func
from sqlalchemy.orm import Session, joinedload

from src.auth import get_current_admin
from src.database.session import get_db
from src.dtos.expense_dto import (
    EXPENSE_CATEGORIES,
    CategoryTotal,
    ExpenseCreate,
    ExpenseResponse,
    ExpenseSummaryResponse,
    ExpenseTrendsResponse,
    ExpenseUpdate,
    MonthlyTrendPoint,
)
from src.models.models import Animal, Expense, User
from src.timezone_ar import today_ar

router = APIRouter(prefix="/expenses", tags=["Expenses"])

CATEGORIES_WITH_ANIMAL = frozenset(
    {
        "desparasitacion_interna",
        "desparasitacion_externa",
        "desparasitacion",
        "veterinario",
        "guarderia",
    }
)


def _validate_category(category: str) -> str:
    key = (category or "").strip().lower()
    if key not in EXPENSE_CATEGORIES and key != "desparasitacion":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Categoría inválida. Usá: {', '.join(EXPENSE_CATEGORIES)}",
        )
    return key


def _resolve_animal_id(category: str, animal_id: Optional[int]) -> Optional[int]:
    if category not in CATEGORIES_WITH_ANIMAL:
        return None
    return animal_id


def _to_response(row: Expense) -> ExpenseResponse:
    return ExpenseResponse(
        id=row.id,
        date=row.date,
        category=row.category,
        amount=float(row.amount or 0),
        notes=row.notes,
        animal_id=row.animal_id,
        animal_name=row.animal.name if row.animal else None,
        created_by=row.created_by,
        created_at=row.created_at,
    )


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    last = monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last)


def _prev_month(year: int, month: int) -> tuple[int, int]:
    if month == 1:
        return year - 1, 12
    return year, month - 1


def _sum_for_month(db: Session, year: int, month: int) -> float:
    total = (
        db.query(func.coalesce(func.sum(Expense.amount), 0.0))
        .filter(extract("year", Expense.date) == year, extract("month", Expense.date) == month)
        .scalar()
    )
    return float(total or 0)


@router.get("/categories")
def list_categories(current_admin: User = Depends(get_current_admin)):
    labels = {
        "desparasitacion_interna": "Desparasitación interna",
        "desparasitacion_externa": "Desparasitación externa",
        "veterinario": "Veterinario",
        "guarderia": "Guardería",
        "comida": "Comida",
        "supermercado": "Supermercado",
        "personal": "Personal",
        "agua": "Agua",
        "luz": "Luz",
        "corta_pasto": "Cortar pasto",
        "arreglos": "Arreglos",
        "otros": "Otros",
    }
    return [{"id": c, "label": labels[c]} for c in EXPENSE_CATEGORIES]


@router.get("/summary", response_model=ExpenseSummaryResponse)
def expenses_summary(
    year: Optional[int] = None,
    month: Optional[int] = None,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    today = today_ar()
    year = year or today.year
    month = month or today.month
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="Mes inválido")

    start, end = _month_bounds(year, month)
    rows = (
        db.query(Expense.category, func.sum(Expense.amount), func.count(Expense.id))
        .filter(Expense.date >= start, Expense.date <= end)
        .group_by(Expense.category)
        .all()
    )
    total = sum(float(r[1] or 0) for r in rows)
    count = sum(int(r[2] or 0) for r in rows)
    by_category = []
    for cat, cat_total, cat_count in rows:
        t = float(cat_total or 0)
        by_category.append(
            CategoryTotal(
                category=cat,
                total=t,
                percent=(t / total * 100) if total else 0.0,
                count=int(cat_count or 0),
            )
        )
    by_category.sort(key=lambda x: x.total, reverse=True)

    py, pm = _prev_month(year, month)
    prev_total = _sum_for_month(db, py, pm)
    delta_percent = None
    if prev_total > 0:
        delta_percent = ((total - prev_total) / prev_total) * 100
    elif total > 0:
        delta_percent = 100.0

    days_in_month = monthrange(year, month)[1]
    is_current = year == today.year and month == today.month
    elapsed_days = today.day if is_current else days_in_month
    elapsed_days = max(elapsed_days, 1)
    daily_average = total / elapsed_days
    projected = (daily_average * days_in_month) if is_current else None
    top = by_category[0].category if by_category else None

    parts = [f"Total del mes: ${total:,.0f}.".replace(",", ".")]
    if delta_percent is not None:
        sign = "arriba" if delta_percent >= 0 else "abajo"
        parts.append(f"Vs mes anterior: {abs(delta_percent):.0f}% {sign}.")
    if projected is not None:
        parts.append(f"Proyección fin de mes: ${projected:,.0f}.".replace(",", "."))
    if top:
        parts.append(f"Mayor rubro: {top}.")

    return ExpenseSummaryResponse(
        year=year,
        month=month,
        total=total,
        count=count,
        by_category=by_category,
        previous_month_total=prev_total,
        delta_percent=delta_percent,
        daily_average=daily_average,
        projected_month_total=projected,
        top_category=top,
        insight=" ".join(parts),
    )


@router.get("/trends", response_model=ExpenseTrendsResponse)
def expenses_trends(
    months: int = Query(12, ge=1, le=24),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    today = today_ar()
    series: List[MonthlyTrendPoint] = []
    y, m = today.year, today.month
    points = []
    for _ in range(months):
        points.append((y, m))
        y, m = _prev_month(y, m)
    points.reverse()

    for year, month in points:
        start, end = _month_bounds(year, month)
        rows = (
            db.query(Expense.category, func.coalesce(func.sum(Expense.amount), 0.0))
            .filter(Expense.date >= start, Expense.date <= end)
            .group_by(Expense.category)
            .all()
        )
        by_cat = {c: 0.0 for c in EXPENSE_CATEGORIES}
        month_total = 0.0
        for cat, cat_total in rows:
            val = float(cat_total or 0)
            by_cat[cat] = val
            month_total += val
        series.append(
            MonthlyTrendPoint(
                year=year,
                month=month,
                label=f"{month:02d}/{year}",
                total=month_total,
                by_category=by_cat,
            )
        )

    avg = sum(p.total for p in series) / len(series) if series else 0.0
    year_pace = avg * 12 if avg else None
    insight = f"Promedio mensual (últimos {months}): ${avg:,.0f}.".replace(",", ".")
    if year_pace:
        insight += f" A este ritmo el año cerraría cerca de ${year_pace:,.0f}.".replace(",", ".")

    return ExpenseTrendsResponse(
        months=months,
        series=series,
        average_monthly=avg,
        year_pace_estimate=year_pace,
        insight=insight,
    )


@router.get("", response_model=List[ExpenseResponse])
def list_expenses(
    year: Optional[int] = None,
    month: Optional[int] = None,
    category: Optional[str] = None,
    animal_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    q = db.query(Expense).options(joinedload(Expense.animal))
    if year is not None:
        q = q.filter(extract("year", Expense.date) == year)
    if month is not None:
        if month < 1 or month > 12:
            raise HTTPException(status_code=400, detail="Mes inválido")
        q = q.filter(extract("month", Expense.date) == month)
    if category:
        q = q.filter(Expense.category == _validate_category(category))
    if animal_id is not None:
        q = q.filter(Expense.animal_id == animal_id)
    rows = q.order_by(Expense.date.desc(), Expense.id.desc()).limit(500).all()
    return [_to_response(r) for r in rows]


@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_expense(
    data: ExpenseCreate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    category = _validate_category(data.category)
    animal_id = _resolve_animal_id(category, data.animal_id)
    if animal_id is not None:
        animal = db.query(Animal).filter(Animal.id == animal_id).first()
        if not animal:
            raise HTTPException(status_code=404, detail="Mascota no encontrada")
    row = Expense(
        date=data.date,
        category=category,
        amount=float(data.amount),
        notes=(data.notes or "").strip() or None,
        animal_id=animal_id,
        created_by=current_admin.id,
    )
    db.add(row)
    db.commit()
    row = (
        db.query(Expense)
        .options(joinedload(Expense.animal))
        .filter(Expense.id == row.id)
        .first()
    )
    return _to_response(row)


@router.put("/{expense_id}", response_model=ExpenseResponse)
def update_expense(
    expense_id: int,
    data: ExpenseUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    row = db.query(Expense).filter(Expense.id == expense_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    payload = data.model_dump(exclude_unset=True)
    if "category" in payload and payload["category"] is not None:
        payload["category"] = _validate_category(payload["category"])
    category = payload.get("category", row.category)
    if "animal_id" in payload or "category" in payload:
        animal_id = _resolve_animal_id(category, payload.get("animal_id", row.animal_id))
        if animal_id is not None:
            animal = db.query(Animal).filter(Animal.id == animal_id).first()
            if not animal:
                raise HTTPException(status_code=404, detail="Mascota no encontrada")
        payload["animal_id"] = animal_id
    if "notes" in payload and payload["notes"] is not None:
        payload["notes"] = payload["notes"].strip() or None
    if "amount" in payload and payload["amount"] is not None:
        payload["amount"] = float(payload["amount"])
    for key, value in payload.items():
        setattr(row, key, value)
    db.commit()
    row = (
        db.query(Expense)
        .options(joinedload(Expense.animal))
        .filter(Expense.id == expense_id)
        .first()
    )
    return _to_response(row)


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    row = db.query(Expense).filter(Expense.id == expense_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    db.delete(row)
    db.commit()
    return None
