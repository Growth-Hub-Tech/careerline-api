"""The dashboard's period and its one-point-per-day series."""

from datetime import date

import pytest

from app.admin.dashboard import DEFAULT_DAYS, MAX_DAYS, daily, period
from app.core.exceptions import BadRequestError

TODAY = date(2026, 12, 18)


def test_the_default_period_is_the_last_thirty_days_ending_today():
    since, until = period(None, None, TODAY)
    assert until == TODAY and (until - since).days + 1 == DEFAULT_DAYS


def test_a_period_is_ordered_and_at_most_a_year():
    assert period(date(2026, 1, 1), date(2026, 1, 1), TODAY) == (date(2026, 1, 1),) * 2
    with pytest.raises(BadRequestError):
        period(date(2026, 2, 1), date(2026, 1, 1), TODAY)
    with pytest.raises(BadRequestError):
        period(date(2024, 1, 1), date(2024, 1, 1).replace(year=2025), TODAY)
    since = date(2026, 1, 1)
    assert period(since, date.fromordinal(since.toordinal() + MAX_DAYS - 1), TODAY)


def test_every_day_has_a_point_and_quiet_days_are_zero():
    points = daily({date(2026, 12, 2): 3}, date(2026, 12, 1), date(2026, 12, 3))
    assert [(p.day.day, p.value) for p in points] == [(1, 0.0), (2, 3.0), (3, 0.0)]
