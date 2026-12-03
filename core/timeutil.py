"""
Time and date helpers.

Times are stored as minutes after midnight (2:30 p.m. = 870), as the proposal
specifies, so every comparison is a plain integer comparison.
"""

import datetime

OPENING = 7 * 60 + 30     # 7:30 a.m. (450)
CLOSING = 21 * 60         # 9:00 p.m. (1260)
SLOT = 30                 # bookings use 30-minute steps


def to_minutes(value):
    """Convert "14:30", a datetime.time, or an int into minutes after midnight."""
    if isinstance(value, int):
        return value
    if isinstance(value, datetime.time):
        return value.hour * 60 + value.minute
    text = str(value).strip()
    hours, minutes = text.split(":")[:2]
    hours, minutes = int(hours), int(minutes)
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        raise ValueError(f"{text} is not a time of day")
    return hours * 60 + minutes


def hhmm(minutes):
    """Minutes after midnight as 24-hour "HH:MM" text (for form fields)."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def clock(minutes):
    """Minutes after midnight as friendly 12-hour text, e.g. 870 -> "2:30 PM"."""
    hours, mins = divmod(int(minutes), 60)
    suffix = "AM" if hours < 12 or hours == 24 else "PM"
    hours12 = hours % 12 or 12
    return f"{hours12}:{mins:02d} {suffix}"


def span(start, end):
    """A time range such as "1:30–2:30 PM" or "11:00 AM–12:30 PM"."""
    a, b = clock(start), clock(end)
    if a[-2:] == b[-2:]:
        return f"{a[:-3]}–{b}"
    return f"{a}–{b}"


def duration_text(minutes):
    hours, mins = divmod(int(minutes), 60)
    if hours and mins:
        return f"{hours} hr {mins} min"
    if hours:
        return f"{hours} hr" if hours == 1 else f"{hours} hrs"
    return f"{mins} min"


def overlaps(start_a, end_a, start_b, end_b):
    """True if [start_a, end_a) and [start_b, end_b) overlap.

    This is the proposal's rule: a conflict exists when the requested start is
    before the existing end AND the requested end is after the existing start.
    Back-to-back bookings (one ends exactly when the other starts) do not
    overlap.
    """
    return start_a < end_b and end_a > start_b


def parse_date(value):
    """Accept a date or an ISO "YYYY-MM-DD" string and return a date."""
    if isinstance(value, datetime.date):
        return value
    return datetime.date.fromisoformat(str(value).strip())


def iso(value):
    """A date (or ISO string) as "YYYY-MM-DD"."""
    return parse_date(value).isoformat()


def nice_date(value, with_year=False):
    """A date as "Thu, Dec 3" (or "Thu, Dec 3, 2026")."""
    d = parse_date(value)
    text = f"{d.strftime('%a')}, {d.strftime('%b')} {d.day}"
    return f"{text}, {d.year}" if with_year else text
