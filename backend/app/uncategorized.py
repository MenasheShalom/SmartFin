"""How transactions without a category count, the same way in the cash flow, the history and
the spending pie: the totals shouldn't wait for them to be sorted.

Money out of any account is day-to-day spending; money into a card is a refund, which reduces
it; money into a bank account is income. Bills for synced cards are marked out of the cash flow
automatically, so they aren't counted on top of the cards' purchases; an uncategorized bill for
another card counts as spending, as it's the only record of it.
"""

from datetime import date
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.budgeting import money
from app.models import Account, AccountType, Transaction, in_cashflow


class UncategorizedTxn(NamedTuple):
    date: date
    income: Decimal
    # Negative for a refund
    spending: Decimal


def uncategorized_txns(
    session: Session, first: date | None, last: date
) -> list[UncategorizedTxn]:
    query = (
        select(Transaction.date, Transaction.amount, Account.account_type)
        .join(Account, Account.id == Transaction.account_id)
        .where(Transaction.date <= last, Transaction.category_id.is_(None), in_cashflow())
    )
    if first is not None:
        query = query.where(Transaction.date >= first)
    zero = Decimal(0)
    return [
        UncategorizedTxn(day, money(amount), zero)
        if amount > 0 and account_type == AccountType.BANK
        else UncategorizedTxn(day, zero, -money(amount))
        for day, amount, account_type in session.execute(query)
    ]
