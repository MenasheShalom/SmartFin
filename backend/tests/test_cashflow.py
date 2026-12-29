from datetime import date
from decimal import Decimal

import pytest

from app.main import app
from sqlalchemy import select

from app.models import Account, AccountType, Budget, Category, CategoryKind
from app.months import get_today
from tests.factories import make_account, make_category, make_txn


@pytest.fixture
def setup(client, session):
    app.dependency_overrides[get_today] = lambda: date(2026, 9, 20)
    income = make_category(session, "משכורת", kind=CategoryKind.INCOME)
    rent = make_category(session, "שכירות")
    insurance = make_category(session, "ביטוח")
    rent.is_fixed = insurance.is_fixed = True
    groceries = make_category(session, "סופר")
    dining = make_category(session, "מסעדות")
    transfers = make_category(session, "העברות", kind=CategoryKind.TRANSFER)
    bank = make_account(session)

    for month, amount in [(6, 14000), (7, 15000), (8, 13000)]:
        make_txn(session, bank, "salary", amount, day=date(2026, month, 10), category=income)
    make_txn(session, bank, "rent", -5000, day=date(2026, 8, 1), category=rent)

    make_txn(session, bank, "rent", -5000, day=date(2026, 9, 1), category=rent)
    make_txn(session, bank, "salary", 14200, day=date(2026, 9, 10), category=income)
    make_txn(session, bank, "card bill", -4000, day=date(2026, 9, 10), category=transfers)
    make_txn(session, bank, "shufersal", -300, day=date(2026, 9, 3), category=groceries)
    make_txn(session, bank, "shufersal", -200, day=date(2026, 9, 14), category=groceries)
    make_txn(session, bank, "aroma", -100, day=date(2026, 9, 20), category=dining)
    make_txn(session, bank, "unknown", -50, day=date(2026, 9, 15))
    make_txn(session, bank, "tomorrow", -999, day=date(2026, 9, 21), category=dining)
    session.add(Budget(category_id=insurance.id, month=date(2026, 9, 1), limit_amount=Decimal(300)))
    session.commit()
    client.put("/api/plans/2026-09", json={"savings_goal": 1000})
    return {"rent": rent, "insurance": insurance}


def test_current_month(client, setup):
    flow = client.get("/api/cashflow").json()
    weeks = flow.pop("weeks")
    assert flow == {
        "month": "2026-09",
        "through": "2026-09-20",
        "days_in_month": 30,
        "days_left": 10,
        # Three-month average is 14,000, but 14,200 already arrived
        "expected_income": "14200.00",
        "income_is_estimate": True,
        "income_received": "14200.00",
        "fixed_expected": "5300.00",
        "fixed_paid": "5000.00",
        "fixed_items": [
            {
                "category_id": setup["insurance"].id,
                "name": "ביטוח",
                "expected": "300.00",
                "paid": "0.00",
                "status": "expected",
            },
            {
                "category_id": setup["rent"].id,
                "name": "שכירות",
                "expected": "5000.00",
                "paid": "5000.00",
                "status": "paid",
            },
        ],
        "savings_goal": "1000.00",
        "variable_budget": "7900.00",
        # 600 so far, 50 with no category yet, and 999 dated tomorrow
        "variable_spent": "1649.00",
        "variable_left": "6251.00",
        # 650 + 10 days x (2/3 x pace 32.50 + 1/3 x plan 263.33): more than the 999 already
        # scheduled for those days, so the 999 isn't added on top
        "projected_variable": "1744.44",
        "forecast": "6155.56",
        # This week's 1843.33, less 100 + 999, over its 7 days left
        "current_week_per_day": "106.33",
        "uncategorized_count": 1,
        "uncategorized_net": "-50.00",
        "uncategorized_spent": "50.00",
        "upcoming_count": 1,
        "upcoming_out": "999.00",
    }
    assert [(w["start"], w["end"], w["budget"], w["spent"], w["is_current"], w["is_past"]) for w in weeks] == [
        ("2026-09-01", "2026-09-05", "1316.67", "300.00", False, True),
        ("2026-09-06", "2026-09-12", "1843.33", "0.00", False, True),
        ("2026-09-13", "2026-09-19", "1843.33", "250.00", False, True),
        ("2026-09-20", "2026-09-26", "1843.33", "1099.00", True, False),
        ("2026-09-27", "2026-09-30", "1053.33", "0.00", False, False),
    ]


def test_set_expected_income(client, setup):
    saved = client.put("/api/plans/2026-09", json={"expected_income": 15000, "savings_goal": 500})
    assert saved.json() == {"month": "2026-09", "expected_income": "15000.00", "savings_goal": "500.00"}
    flow = client.get("/api/cashflow?month=2026-09").json()
    assert flow["expected_income"] == "15000.00"
    assert flow["income_is_estimate"] is False
    assert flow["variable_budget"] == "9200.00"


def test_future_month_is_a_plan(client, setup):
    flow = client.get("/api/cashflow?month=2026-10").json()
    assert flow["through"] is None
    assert flow["days_left"] == 31
    # Average of July, August, September
    assert flow["expected_income"] == "14066.67"
    assert [i["name"] for i in flow["fixed_items"]] == ["שכירות"]
    assert flow["variable_budget"] == "9066.67"
    assert flow["forecast"] == "0.00"
    assert flow["current_week_per_day"] is None


def test_past_month_projects_actual_spending(client, setup):
    flow = client.get("/api/cashflow?month=2026-08").json()
    assert flow["through"] == "2026-08-31"
    assert flow["days_left"] == 0
    assert flow["projected_variable"] == flow["variable_spent"]


def test_a_bill_budgeted_at_zero_stays_listed(client, setup):
    client.put(f"/api/budgets/2026-09/{setup['insurance'].id}", json={"limit_amount": 0})
    items = {i["name"]: i for i in client.get("/api/cashflow").json()["fixed_items"]}
    assert items["ביטוח"]["status"] == "skipped"
    assert items["ביטוח"]["expected"] == "0.00"


def test_plan_validation(client):
    assert client.put("/api/plans/2026-13", json={}).status_code == 422
    assert client.put("/api/plans/2026-09", json={"savings_goal": -1}).status_code == 422


def test_scheduled_charges_set_the_floor_of_the_forecast(client, session, setup):
    dining = session.scalars(select(Category).where(Category.name == "מסעדות")).one()
    bank = session.scalars(select(Account)).first()
    # Installments due later this month: more than the pace expects for those days
    make_txn(session, bank, "ivory 3/4", -1500, day=date(2026, 9, 27), category=dining)
    make_txn(session, bank, "next month", -700, day=date(2026, 10, 2), category=dining)
    session.commit()
    flow = client.get("/api/cashflow").json()
    assert flow["variable_spent"] == "3149.00"
    # 650 so far + max(999 + 1500 scheduled, 1094.44 expected)
    assert flow["projected_variable"] == "3149.00"
    assert (flow["upcoming_count"], flow["upcoming_out"]) == (2, "2499.00")
    october = client.get("/api/cashflow?month=2026-10").json()
    assert october["variable_spent"] == "700.00"
    assert october["upcoming_count"] == 1


def week_of(flow, day):
    return next(w for w in flow["weeks"] if w["start"] <= day <= w["end"])


@pytest.fixture
def card(session):
    card = make_account(session, "isracard")
    card.account_type = AccountType.CREDIT_CARD
    session.commit()
    return card


def test_uncategorized_money_out_is_day_to_day_spending(client, session, setup, card):
    before = client.get("/api/cashflow").json()
    make_txn(session, card, "food delivery", -260, day=date(2026, 9, 16))
    session.commit()
    after = client.get("/api/cashflow").json()
    assert Decimal(after["variable_spent"]) - Decimal(before["variable_spent"]) == 260
    assert Decimal(before["variable_left"]) - Decimal(after["variable_left"]) == 260
    week = week_of(after, "2026-09-16")
    # 200 filed, the fixture's 50 from the bank, and this 260
    assert (week["spent"], week["uncategorized_spent"]) == ("510.00", "310.00")
    assert after["uncategorized_spent"] == "310.00"


def test_uncategorized_refund_and_deposit_on_one_day_stay_apart(client, session, setup, card):
    before = client.get("/api/cashflow").json()
    day = date(2026, 9, 16)
    make_txn(session, card, "refund", 40, day=day)
    make_txn(session, make_account(session), "deposit", 500, day=day)
    session.commit()
    after = client.get("/api/cashflow").json()
    assert Decimal(before["variable_spent"]) - Decimal(after["variable_spent"]) == 40
    assert Decimal(after["income_received"]) - Decimal(before["income_received"]) == 500


def test_uncategorized_out_of_the_cash_flow_does_not_count(client, session, setup):
    before = client.get("/api/cashflow").json()
    bank = make_account(session)
    make_txn(session, bank, "isracard", -4000, day=date(2026, 9, 16), card_bill=True)
    make_txn(session, bank, "to savings", -3000, day=date(2026, 9, 16), out_of_cashflow=True)
    session.commit()
    assert client.get("/api/cashflow").json() == before


def test_filing_a_transaction_keeps_the_total(client, session, setup, card):
    dining = session.scalars(select(Category).where(Category.name == "מסעדות")).one()
    txn = make_txn(session, card, "food delivery", -260, day=date(2026, 9, 16))
    session.commit()
    before = client.get("/api/cashflow").json()
    txn.category_id = dining.id
    session.commit()
    after = client.get("/api/cashflow").json()
    for field in ("variable_spent", "projected_variable", "forecast", "income_received"):
        assert after[field] == before[field]
    assert before["uncategorized_spent"] == "310.00"
    assert after["uncategorized_spent"] == "50.00"


def test_uncategorized_later_this_month_is_upcoming(client, session, setup, card):
    make_txn(session, card, "installment", -120, day=date(2026, 9, 28))
    session.commit()
    flow = client.get("/api/cashflow").json()
    assert (flow["upcoming_count"], flow["upcoming_out"]) == (2, "1119.00")
    assert week_of(flow, "2026-09-28")["spent"] == "120.00"


def test_month_agrees_with_the_history(client, session, setup, card):
    make_txn(session, card, "food delivery", -260, day=date(2026, 9, 16))
    make_txn(session, make_account(session), "deposit", 500, day=date(2026, 9, 16))
    session.commit()
    flow = client.get("/api/cashflow").json()
    history = {m["month"]: m for m in client.get("/api/history").json()}["2026-09"]
    # The fixture's old-style "transfer" category is in neither
    spent = Decimal(flow["fixed_paid"]) + Decimal(flow["variable_spent"])
    transfers = Decimal(4000)
    assert spent == Decimal(history["expenses"]) - transfers
    assert flow["income_received"] == history["income"]
