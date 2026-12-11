"""Income for a month: the monthly income the user gave us, plus other money they recorded.

Recorded salary is left out, because the stated monthly income already is the salary:
counting "Maosh oldim 5 million" again would double it. Bonuses, transfers, cashback and
side jobs are added on top of it.
"""
import re

SALARY_RE = re.compile(r"maosh|oylik|avans|stipend|salary|зарплат|аванс|стипенди", re.IGNORECASE)


def is_salary(description: str) -> bool:
    return bool(SALARY_RE.search(description or ""))


def month_income(stated: float, recorded: list[tuple[str, float]]) -> tuple[float, float]:
    """(description, amount) of this month's income rows -> (income this month, extra)."""
    extra = sum(amount for desc, amount in recorded if not is_salary(desc))
    return stated + extra, extra
