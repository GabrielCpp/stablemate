from ostler.words import *
from datetime import date, timedelta
from ..values.today import Today
from ..values.loan import Loan

@rule((("2026-12-25", 14), "2027-01-08"), (("2026-02-27", 1), "2026-02-28"), (("2028-02-28", 1), "2028-02-29"))
def due_day(today: Today.day, days: Loan.days):
    """The calendar day that many days after today, in the same form."""
    return (date.fromisoformat(today) + timedelta(days=days)).isoformat()
