from dataclasses import dataclass
from datetime import datetime, date, timedelta
import itertools
import math
from typing import Iterable, Optional
import pytz

from keboola.utils import parse_datetime_interval
from keboola.component.exceptions import UserException

DAY = timedelta(days=1)
WEEK = 7 * DAY
TIMEZONE = pytz.timezone('CET')
ALLOWED_GRANULARITIES_FOR_ITEM_AND_CATEGORY_REPORTS = ('daily', 'monthly', 'entire_period')
ALLOWED_GRANULARITIES_FOR_AGGREGATED_REPORTS = ('hourly', 'daily', 'monthly')
DEFAULT_GRANULARITY = 'entire_period'
MAX_REPORT_PERIOD_FOR_ITEM_AND_CATEGORY_REPORTS = timedelta(days=31)


def month_breaks_expanding_between(start_date: date, end_date: date):
    """
    Given two instances of ``datetime.date``, generate a list of dates on
    the 1st of every month between the two dates (inclusive) and one extra month at the end.

    e.g. "5 Jan 2020" to "17 May 2020" would generate:

        1 Jan 2020, 1 Feb 2020, 1 Mar 2020, 1 Apr 2020, 1 May 2020, 1 June 2020

    """
    if start_date > end_date:
        raise ValueError(f"Start date {start_date} is not before end date {end_date}")

    year = start_date.year
    month = start_date.month

    while (year, month) <= (end_date.year, end_date.month):
        yield date(year, month, 1)
        if month == 12:
            month = 1
            year += 1
        else:
            month += 1
    yield date(year, month, 1)


def year_breaks_expanding_between(start_date: date, end_date: date):
    """
    Given two instances of ``datetime.date``, generate a list of dates on
    the 1st day of every year between the two dates (inclusive) and one extra year at the end.

    e.g. "5 Jan 2019" to "17 May 2022" would generate:

        1 Jan 2019, 1 Jan 2020, 1 Jan 2021, 1 Jan 2022, 1 Jan 2023

    """
    if start_date > end_date:
        raise ValueError(f"Start date {start_date} is not before end date {end_date}")

    year = start_date.year

    while year <= end_date.year:
        yield date(year, 1, 1)
        year += 1
    yield date(year, 1, 1)


@dataclass(slots=True, frozen=True)
class UnixTimestampPeriod:
    timestamp_from: int
    timestamp_to: int


@dataclass(slots=True)
class DatetimePeriod:
    datetime_from: datetime
    datetime_to: datetime

    def to_unix_timestamp_period(self):
        return UnixTimestampPeriod(timestamp_from=round(self.datetime_from.timestamp()),
                                   timestamp_to=round(self.datetime_to.timestamp()))

    @classmethod
    def from_unix_timestamp_period(cls, unix_timestamp_period: UnixTimestampPeriod, timezone=TIMEZONE):
        return cls(datetime_from=datetime.fromtimestamp(unix_timestamp_period.timestamp_from, tz=timezone),
                   datetime_to=datetime.fromtimestamp(unix_timestamp_period.timestamp_to, tz=timezone))

    def __str__(self) -> str:
        return (f'Period from {self.datetime_from.isoformat(timespec="seconds")}'
                f' to {self.datetime_to.isoformat(timespec="seconds")}')

    @property
    def total_days(self):
        return (self.datetime_to - self.datetime_from).days

    @classmethod
    def from_breaks(cls, breaks: Iterable[date]):
        start_datetimes = (datetime(year=start_date.year, month=start_date.month,
                                    day=start_date.day).astimezone(TIMEZONE).replace(hour=0,
                                                                                     minute=0,
                                                                                     second=0,
                                                                                     microsecond=0,
                                                                                     fold=0) for start_date in breaks)
        return [
            cls(datetime_from=start_end[0], datetime_to=start_end[1])
            for start_end in itertools.pairwise(start_datetimes)
        ]

    def split_to_days(self):
        return [
            self.__class__(datetime_from=self.datetime_from + i * DAY, datetime_to=self.datetime_from + (i + 1) * DAY)
            for i in range(self.total_days)
        ]

    def split_to_weeks(self):
        start_of_week = self.datetime_from - self.datetime_from.weekday() * DAY
        number_of_weeks = math.ceil(self.total_days / 7.0)
        return [
            self.__class__(datetime_from=start_of_week + i * WEEK, datetime_to=start_of_week + (i + 1) * WEEK)
            for i in range(number_of_weeks)
        ]

    def split_to_months(self):
        breaks = month_breaks_expanding_between(self.datetime_from.date(), self.datetime_to.date())
        return self.from_breaks(breaks)

    def split_to_years(self):
        breaks = year_breaks_expanding_between(self.datetime_from.date(), self.datetime_to.date())
        return self.from_breaks(breaks)


def parse_period_specs_basic(period_start: str, period_end: str):
    start_datetime_raw, end_datetime_raw = parse_datetime_interval(period_start, period_end)

    if start_datetime_raw.tzinfo is None:
        start_datetime_raw = start_datetime_raw.replace(tzinfo=pytz.UTC)
    if end_datetime_raw.tzinfo is None:
        end_datetime_raw = end_datetime_raw.replace(tzinfo=pytz.UTC)

    start_datetime, end_datetime = start_datetime_raw.astimezone(TIMEZONE), end_datetime_raw.astimezone(TIMEZONE)

    return DatetimePeriod(datetime_from=start_datetime, datetime_to=end_datetime)


def parse_period_specs_for_item_and_category_reports(period_start: str,
                                                     period_end: str,
                                                     granularity: Optional[str] = None):
    if granularity in (None, ''):
        granularity = DEFAULT_GRANULARITY
    if granularity not in ALLOWED_GRANULARITIES_FOR_ITEM_AND_CATEGORY_REPORTS:
        raise UserException(f"Granularity for by item and by category shop statisitcs reports must be one"
                            f" of {', '.join(ALLOWED_GRANULARITIES_FOR_ITEM_AND_CATEGORY_REPORTS)}.")

    period = parse_period_specs_basic(period_start, period_end)

    if granularity == 'entire_period':
        if period.datetime_to - period.datetime_from > MAX_REPORT_PERIOD_FOR_ITEM_AND_CATEGORY_REPORTS:
            raise UserException(f"When using the entire_period granularity,"
                                f" the time difference must be at most"
                                f" {MAX_REPORT_PERIOD_FOR_ITEM_AND_CATEGORY_REPORTS.days} days.")
        return [DatetimePeriod(datetime_from=period.datetime_from, datetime_to=period.datetime_to)]

    period.datetime_from = period.datetime_from.replace(hour=0, minute=0, second=0, microsecond=0, fold=0)
    period.datetime_to = (period.datetime_to + DAY).replace(hour=0, minute=0, second=0, microsecond=0, fold=0)
    if granularity == 'daily':
        return period.split_to_days()
    elif granularity == 'monthly':
        return period.split_to_months()


def parse_period_specs_for_aggregated_reports(period_start: str, period_end: str, granularity: str):
    if granularity not in ALLOWED_GRANULARITIES_FOR_AGGREGATED_REPORTS:
        raise UserException(f"Granularity for aggregated shop statistics reports must be one"
                            f" of {', '.join(ALLOWED_GRANULARITIES_FOR_AGGREGATED_REPORTS)}.")

    period = parse_period_specs_basic(period_start, period_end)

    if granularity == 'hourly':
        if period.total_days <= 7:
            return [period]
        else:
            return period.split_to_weeks()

    period.datetime_from = period.datetime_from.replace(hour=0, minute=0, second=0, microsecond=0, fold=0)
    period.datetime_to = (period.datetime_to + DAY).replace(hour=0, minute=0, second=0, microsecond=0, fold=0)
    if granularity == 'daily':
        if period.total_days <= 28:
            return [period]
        else:
            return period.split_to_months()
    elif granularity == "monthly":
        if period.total_days <= 365:
            return [period]
        else:
            return period.split_to_years()
