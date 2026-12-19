"""The admin dashboard: figures from each domain's owner, for a date range, with one point per
day. Nothing here reads another domain's tables."""

from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts import directory as accounts
from app.ai import admin as ai_admin
from app.assessments import stats as assessment_stats
from app.billing import reports
from app.core.exceptions import BadRequestError
from app.organisations import directory as organisations
from app.schemas.admin_management import DailyPoint, Dashboard, DashboardSeries, DashboardTotals
from app.schemas.common import Money

DEFAULT_DAYS = 30
MAX_DAYS = 366


def period(since: date | None, until: date | None, today: date) -> tuple[date, date]:
    """[since, until], both included: the last DEFAULT_DAYS by default, at most MAX_DAYS."""
    until = until or today
    since = since or until - timedelta(days=DEFAULT_DAYS - 1)
    if since > until:
        raise BadRequestError("since must be on or before until")
    if (until - since).days + 1 > MAX_DAYS:
        raise BadRequestError(f"A period is at most {MAX_DAYS} days")
    return since, until


def daily(
    values: Mapping[date, int | float | Decimal], since: date, until: date
) -> list[DailyPoint]:
    """One point per day of [since, until]; a day with nothing is 0."""
    days = (until - since).days + 1
    return [
        DailyPoint(day=day, value=float(values.get(day, 0)))
        for day in (since + timedelta(days=n) for n in range(days))
    ]


async def dashboard(db: AsyncSession, since: date | None, until: date | None) -> Dashboard:
    since, until = period(since, until, datetime.now(UTC).date())
    individuals, signups = await accounts.stats(db, since, until)
    organisation_count, members = await organisations.stats(db)
    tests = await assessment_stats.stats(db, since, until)
    money = await reports.stats(db, since, until)
    start = datetime.combine(since, time.min, tzinfo=UTC)
    end = datetime.combine(until + timedelta(days=1), time.min, tzinfo=UTC)
    ai = await ai_admin.usage_stats(db, start, end)
    budget = (await ai_admin.balance(db)).internal
    return Dashboard(
        since=since,
        until=until,
        totals=DashboardTotals(
            individuals=individuals,
            organisations=organisation_count,
            organisation_members=members,
            signups=sum(signups.values()),
            assessments_created=tests.assessments_created,
            attempts_started=tests.attempts_started,
            attempts_completed=tests.attempts_completed,
            ai_requests=ai.requests,
            ai_failed_requests=ai.failed,
            ai_tokens=ai.tokens,
            ai_cost_usd=ai.cost_usd,
            ai_remaining_this_month_usd=budget.remaining_this_month_usd,
            revenue=Money(amount=money.revenue, currency=reports.REVENUE_CURRENCY),
            payments_succeeded=money.succeeded,
            payments_failed=money.failed,
            active_subscriptions=money.active_subscriptions,
        ),
        series=DashboardSeries(
            signups=daily(signups, since, until),
            attempts_completed=daily(tests.completed_by_day, since, until),
            revenue=daily(money.revenue_by_day, since, until),
            ai_cost_usd=daily(ai.cost_by_day, since, until),
        ),
    )
