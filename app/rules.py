"""MSMED s.15 / Income-tax s.37(2)(g)-style payment deadline check. Dates computed in code."""
from datetime import date, timedelta

MAX_DAYS, NO_AGREEMENT_DAYS = 45, 15


def check_payment(acceptance_date, agreed_days, supplier_class, supplier_is_trader=None,
                  paid_date=None, today=None) -> dict:
    """Dates are datetime.date. Returns verdict + reasoning + computed deadline."""
    today = today or date.today()
    if supplier_class not in ("micro", "small") or supplier_is_trader is True:
        return {"verdict": "not applicable", "why": "Rule covers micro/small non-trader suppliers (Udyam class)."}
    if acceptance_date is None or supplier_class is None or supplier_is_trader is None:
        return {"verdict": "not enough information",
                "why": "Need acceptance date, supplier Udyam class and whether supplier is a trader."}
    days = min(agreed_days, MAX_DAYS) if agreed_days else NO_AGREEMENT_DAYS
    deadline = acceptance_date + timedelta(days=days)
    end = paid_date or today
    late = (end - deadline).days
    base = {"deadline": deadline.isoformat(), "days_allowed": days,
            "capped": bool(agreed_days and agreed_days > MAX_DAYS)}
    if late > 0:
        return {**base, "verdict": "possible issue", "days_late": late,
                "why": f"{'Paid' if paid_date else 'Unpaid as of today;'} {late} days after deadline {deadline}."}
    return {**base, "verdict": "looks consistent", "days_late": 0,
            "why": f"Within {days} days (deadline {deadline})."}
