"""
Booking rules, taken from the CFMO Facilities and Equipment Use Guidelines
and the CFMO HE Reservation Form.

Every rule returns a RuleViolation(field, message) instead of raising, so the
web form can show each message beside the field that caused it.

Rules checked here (the overlap check lives in the manager):
  1. Every required field is filled in (incomplete forms are not accepted).
     Only the event title is optional.
  2. The room exists in the directory (hash table lookup).
  3. The end time is after the start time, on the same day.
  4. The booking falls between 7:30 a.m. and 9:00 p.m.
  5. Times are on 30-minute steps.
  6. Participants are between 1 and the room's capacity.
  7. The date is at least 3 clear working days ahead and at most 1 month
     ahead (HE reservation policy 2). Sundays and holidays are not working
     days, and rooms can't be booked on them (the CFMO is closed).
  8. No classes on Tuesday or Friday, 5:00-6:30 p.m. (co-curricular hour,
     HE reservation policy 15).
  9. Escaler Hall, Faura AVR and Ching Tan Room are not for classes and need
     at least two-thirds of their capacity.
"""

import calendar
import datetime

from .dynamic_array import DynamicArray
from .timeutil import CLOSING, OPENING, SLOT, clock, nice_date, overlaps, parse_date

LEAD_WORKING_DAYS = 3
SUNDAY = 6
CO_CURRICULAR_DAYS = (1, 4)                 # Tuesday, Friday (Monday = 0)
CO_CURRICULAR_START = 17 * 60               # 5:00 p.m.
CO_CURRICULAR_END = 18 * 60 + 30            # 6:30 p.m.
REQUIRED_FIELDS = ("room", "date", "start", "end", "requester", "organization", "participants", "purpose")


class RuleViolation:
    """One broken rule: which form field it belongs to and what to tell the user."""

    __slots__ = ("field", "message")

    def __init__(self, field, message):
        self.field = field
        self.message = message

    def __repr__(self):
        return f"RuleViolation({self.field!r}, {self.message!r})"


def is_holiday(day, holidays):
    return holidays is not None and holidays.contains(day.isoformat())


def is_working_day(day, holidays=None):
    """Sundays and holidays are not working days (Saturdays are)."""
    return day.weekday() != SUNDAY and not is_holiday(day, holidays)


def closed_reason(day, holidays=None):
    """Why rooms can't be booked on ``day`` ("Sunday", "a holiday"), or "" if they can."""
    if day.weekday() == SUNDAY:
        return "Sunday"
    if is_holiday(day, holidays):
        return "a holiday"
    return ""


def clear_working_days_between(today, target, holidays=None):
    """Count working days strictly between ``today`` and ``target``. O(days)."""
    count = 0
    day = today + datetime.timedelta(days=1)
    while day < target:
        if is_working_day(day, holidays):
            count += 1
        day += datetime.timedelta(days=1)
    return count


def earliest_bookable_date(today, holidays=None):
    """The first working day that has at least 3 clear working days before it."""
    day = today + datetime.timedelta(days=1)
    while (clear_working_days_between(today, day, holidays) < LEAD_WORKING_DAYS
           or not is_working_day(day, holidays)):
        day += datetime.timedelta(days=1)
    return day


def add_one_month(day):
    """Same day next month, clamped to the month's last day (Jan 31 -> Feb 28)."""
    year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
    last_day = calendar.monthrange(year, month)[1]
    return datetime.date(year, month, min(day.day, last_day))


def validate_request(request, room, today, holidays=None, *,
                     enforce_lead_time=True, enforce_special_halls=True):
    """Check a BookingRequest against every rule. Returns a DynamicArray of violations.

    ``room`` is the Room found in the directory (None if it does not exist).
    """
    problems = DynamicArray()

    # 1. Required fields --------------------------------------------------
    for field in REQUIRED_FIELDS:
        value = getattr(request, field)
        if value is None or value == "":
            problems.append(RuleViolation(field, "This field is required."))
    if len(problems):
        return problems          # later rules need these values

    # 2. Room exists --------------------------------------------------------
    if room is None:
        problems.append(RuleViolation("room", f"There is no room called “{request.room}” in the directory."))
        return problems

    # 3-5. Times ----------------------------------------------------------
    if request.end <= request.start:
        problems.append(RuleViolation("end", "End time must be after the start time."))
    if request.start < OPENING or request.end > CLOSING:
        problems.append(RuleViolation(
            "start", f"Bookings must fall between {clock(OPENING)} and {clock(CLOSING)}."))
    if request.start % SLOT or request.end % SLOT:
        problems.append(RuleViolation("start", "Use 30-minute steps, such as 1:00 or 1:30."))

    # 6. Participants -----------------------------------------------------
    if request.participants < 1:
        problems.append(RuleViolation("participants", "There must be at least 1 participant."))
    elif request.participants > room.capacity:
        problems.append(RuleViolation(
            "participants", f"{room.code} holds {room.capacity} people; you entered {request.participants}."))

    # 7. Lead time ----------------------------------------------------------
    day = parse_date(request.date)
    if enforce_lead_time:
        if day <= today:
            problems.append(RuleViolation("date", "Choose a future date."))
        else:
            if clear_working_days_between(today, day, holidays) < LEAD_WORKING_DAYS:
                earliest = earliest_bookable_date(today, holidays)
                problems.append(RuleViolation(
                    "date",
                    "Book at least 3 clear working days ahead (Sundays and holidays don't count). "
                    f"The earliest working day you can book today is {nice_date(earliest)}."))
            latest = add_one_month(today)
            if day > latest:
                problems.append(RuleViolation(
                    "date", f"You can book at most one month ahead (until {nice_date(latest)})."))
    closed = closed_reason(day, holidays)
    if closed:
        problems.append(RuleViolation(
            "date", f"{nice_date(day)} is {closed}. Rooms can't be booked on Sundays or holidays."))

    # 8. Co-curricular hour -----------------------------------------------
    if (request.purpose == "Class" and day.weekday() in CO_CURRICULAR_DAYS
            and overlaps(request.start, request.end, CO_CURRICULAR_START, CO_CURRICULAR_END)):
        problems.append(RuleViolation(
            "purpose",
            "Classes can't be held on Tuesdays and Fridays from 5:00 to 6:30 PM "
            "(the co-curricular hour)."))

    # 9. Special halls ----------------------------------------------------
    if enforce_special_halls and room.special:
        if request.purpose == "Class":
            problems.append(RuleViolation("purpose", f"{room.name} can't be reserved for regular classes."))
        minimum = -(-2 * room.capacity // 3)          # ceiling of 2/3 of capacity
        if request.participants < minimum:
            problems.append(RuleViolation(
                "participants",
                f"{room.name} needs at least {minimum} participants (two-thirds of its {room.capacity} seats)."))

    return problems
