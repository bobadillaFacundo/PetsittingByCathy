"""Alta y edición de gastos admin."""

import pytest

from src.dtos.expense_dto import ExpenseUpdate


def test_expense_update_accepts_date_and_category():
    data = ExpenseUpdate.model_validate(
        {
            "date": "2026-12-23",
            "category": "supermercado",
            "amount": 1500,
            "notes": "Compra",
            "animal_id": None,
        }
    )
    assert str(data.date) == "2026-12-23"
    assert data.category == "supermercado"


@pytest.mark.api
class TestExpensesApi:
    def test_create_and_change_category(self, client, auth_headers, seed):
        created = client.post(
            "/expenses",
            json={
                "date": "2026-12-23",
                "category": "comida",
                "amount": 2500,
                "notes": "Bolsa de alimento",
            },
            headers=auth_headers,
        )
        assert created.status_code == 201, created.text
        expense_id = created.json()["id"]
        assert created.json()["category"] == "comida"

        updated = client.put(
            f"/expenses/{expense_id}",
            json={
                "date": "2026-12-23",
                "category": "supermercado",
                "amount": 2500,
                "notes": "Bolsa de alimento",
                "animal_id": None,
            },
            headers=auth_headers,
        )
        assert updated.status_code == 200, updated.text
        body = updated.json()
        assert body["category"] == "supermercado"
        assert body["date"] == "2026-12-23"
        assert body["amount"] == 2500
