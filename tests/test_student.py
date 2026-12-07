"""Pruebas propias del estudiante (TODO EXAMEN 5).

Cada prueba agrega una condición que las pruebas visibles no cubren.
"""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.store import store

from .conftest import graphql
from .test_visible import CREATE, SERIES, transaction_input


def series_variables(account_id: str, from_date: str, to_date: str) -> dict:
    return {"accountId": account_id, "fromDate": from_date, "toDate": to_date}


def test_single_day_period_moves_earlier_activity_to_opening_and_ignores_later_days(
    client: TestClient,
) -> None:
    # Banco el 2 de noviembre: base 1000 + 200 (31/oct) + 300 (1/nov) = 1500.
    # El egreso de 100 cae justo en fromDate == toDate; el ingreso del 4 no participa.
    payload = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        series_variables("account-a-bank", "2026-11-02", "2026-11-02"),
    )

    assert "errors" not in payload
    series = payload["data"]["accountFinancialSeries"]
    assert series["openingBalance"] == "1500.00"
    assert [point["date"] for point in series["points"]] == ["2026-11-02"]
    point = series["points"][0]
    assert (point["totalIncome"], point["totalExpense"], point["net"]) == (
        "0.00",
        "100.00",
        "-100.00",
    )
    net_sum = sum(Decimal(p["net"]) for p in series["points"])
    assert Decimal(series["closingBalance"]) == Decimal(series["openingBalance"]) + net_sum
    assert series["closingBalance"] == point["balance"] == "1400.00"


def test_company_b_cannot_create_a_transaction_in_a_company_a_account(
    client: TestClient,
) -> None:
    rows_before = len(store.transactions)
    payload = graphql(
        client,
        "admin-empresa-b",
        CREATE,
        {"input": transaction_input(key="cross-company-key")},
    )

    assert payload["data"] is None
    assert payload["errors"][0]["message"] == "Cuenta no disponible"
    assert "Banco" not in str(payload) and "company-a" not in str(payload)
    assert len(store.transactions) == rows_before


def test_same_key_with_equivalent_decimal_amount_is_the_same_operation(
    client: TestClient,
) -> None:
    # "25" y "25.00" son el mismo importe al normalizarlo como Decimal.
    first = graphql(
        client, "admin-empresa-a", CREATE, {"input": transaction_input(key="k", amount="25")}
    )
    retry = graphql(
        client, "admin-empresa-a", CREATE, {"input": transaction_input(key="k", amount="25.00")}
    )
    other_key = graphql(
        client, "admin-empresa-a", CREATE, {"input": transaction_input(key="k2", amount="25.00")}
    )

    assert "errors" not in first and "errors" not in retry and "errors" not in other_key
    first_id = first["data"]["createTransaction"]["id"]
    assert retry["data"]["createTransaction"]["id"] == first_id
    # Una llave distinta con los mismos datos es un movimiento legítimo nuevo.
    assert other_key["data"]["createTransaction"]["id"] != first_id
    assert sum(item.idempotency_key in {"k", "k2"} for item in store.transactions) == 2
