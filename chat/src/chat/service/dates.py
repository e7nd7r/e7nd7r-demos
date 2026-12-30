from datetime import date, timedelta
from typing import Literal, get_args

from pydantic import BaseModel, Field, JsonValue

from chat.service.ports import ActionFailed

Weekday = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAYS: tuple[Weekday, ...] = get_args(Weekday)


class RelativeDate(BaseModel):
    weekday: Weekday | None = Field(
        default=None,
        description="The first one after the starting date, never that same day. "
        '"Friday", "this Friday" and "next Friday" are all `friday`. '
        '"From Friday to Monday" is `friday`, and then `monday` with `after` = that Friday. '
        '"Friday of next week" is `monday`, and then `friday` with `after` = that Monday.',
    )
    days: int | None = Field(
        default=None,
        ge=0,
        le=730,
        description="How many days after the starting date. "
        '"Today", or "this weekend" said on a Friday or a Saturday, is 0. '
        '"In two weeks" and "en quince días" are 14. "En ocho días" is 7.',
    )
    after: date | None = Field(
        default=None,
        description="The starting date, exact. Without it, the date of the visitor's last message.",
    )


def resolve_date(wanted: RelativeDate, today: date) -> JsonValue:
    start = wanted.after or today
    if wanted.weekday is not None and wanted.days is None:
        days = (WEEKDAYS.index(wanted.weekday) - start.weekday()) % 7 or 7
    elif wanted.days is not None and wanted.weekday is None:
        days = wanted.days
    else:
        raise ActionFailed("Give either a weekday or a number of days.")
    day = start + timedelta(days=days)
    return {"date": day.isoformat(), "weekday": WEEKDAYS[day.weekday()]}
