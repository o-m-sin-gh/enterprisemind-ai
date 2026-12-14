"""Working-day arithmetic for the India offices (holiday_calendar_2026.txt)."""

from __future__ import annotations

from datetime import date, timedelta

# Fixed holidays from the corpus document "Public Holiday Calendar 2026". Other years are
# not published in the corpus, so only weekends are excluded for them.
FIXED_HOLIDAYS = {
    date(2026, 1, 26), date(2026, 3, 4), date(2026, 4, 3), date(2026, 5, 1),
    date(2026, 8, 15), date(2026, 9, 14), date(2026, 10, 2), date(2026, 10, 20),
    date(2026, 11, 9), date(2026, 12, 25),
}  # fmt: skip


def is_working_day(d: date) -> bool:
    return d.weekday() < 5 and d not in FIXED_HOLIDAYS


def working_days(start: date, end: date) -> int:
    n, d = 0, start
    while d <= end:
        n += is_working_day(d)
        d += timedelta(days=1)
    return n


def add_working_days(d: date, n: int) -> date:
    step = 1 if n >= 0 else -1
    left = abs(n)
    while left:
        d += timedelta(days=step)
        left -= is_working_day(d)
    return d
