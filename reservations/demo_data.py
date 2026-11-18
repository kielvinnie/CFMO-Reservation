"""
Sample reservations for the demo (used by `python manage.py reset_demo_data`).

The bookings are placed around "today" so the dashboard always has something
to show. One day is set up to replay the proposal's example: on the first
bookable day, CTC 102 has a 1:30-2:30 PM booking, so a request for 2:00-3:00
clashes and EagleSpace offers 2:30-3:30 instead. Bea Tan is already waiting
for 1:30-2:00, so when an admin cancels the 1:30 booking, the waitlist books
her (and anyone queued behind her who now fits) automatically.

Every booking has an owner: the username of the account that made it. The
student demo account "andrew" owns a few bookings of his own; the rest belong
to other students (e.g. "maria.santos"), so andrew sees them only as
"Reserved".

This module has no Django imports; it only uses the core.
"""

import datetime
import random

from core import storage
from core.dynamic_array import DynamicArray
from core.manager import ReservationManager
from core.models import CANCELLED, CONFIRMED, PURPOSES, BookingRequest, WaitlistEntry
from core.sorting import merge_sort
from core.timeutil import CLOSING, OPENING, hhmm, overlaps
from core.validation import CO_CURRICULAR_DAYS, CO_CURRICULAR_END, CO_CURRICULAR_START, earliest_bookable_date, \
    is_working_day

PEOPLE = (
    "Juan Dela Cruz", "Maria Santos", "Jose Reyes", "Ana Garcia", "Paolo Lim", "Bea Tan", "Carlo Mendoza",
    "Isabel Cruz", "Miguel Torres", "Sofia Ramos", "Gabriel Uy", "Andrea Villanueva", "Rafael Aquino",
    "Camille Bautista", "Nico Fernandez", "Patricia Go",
)
ORGANIZATIONS = (
    "Mathematics Society", "Film Circle", "Robotics Club", "Debate Club", "Glee Club", "Chess Club",
    "Student Council", "Management Society", "Computer Society", "Economics Society", "Theater Guild",
    "Dept. of Information Systems and Computer Science", "Dept. of Mathematics", "Office of Student Activities",
)
COURSES = ("MSYS 30", "CSCI 22", "MATH 31.2", "ECON 110", "MKTG 101", "PHYS 51", "HIST 13", "ENGL 11", "THEO 11")
TITLES = {
    "Meeting / General Assembly": ("General Assembly", "Officers' Planning Meeting", "Committee Meeting",
                                   "Org Orientation"),
    "Seminar / Workshop": ("Intro to Python Workshop", "Resume Writing Workshop", "Data Visualization Seminar",
                           "Research Methods Clinic"),
    "Talk / Symposium": ("Guest Talk on Data Ethics", "Career Talk", "Alumni Panel", "Research Symposium"),
    "Film Viewing": ("Film Showing and Discussion", "Documentary Night"),
    "Rehearsal": ("Concert Rehearsal", "Play Rehearsal", "Choir Practice"),
    "Exhibit": ("Student Art Exhibit",),
    "Reception": ("Welcome Reception",),
    "Performance": ("Recital",),
    "Others": ("Study Group", "Thesis Consultation", "Mock Interviews"),
}
# Popular rooms used for random bookings (CTC 102 is the demo room).
FEATURED = ("CTC 102", "CTC 105", "CTC 203", "Sec A 202", "Sec A 204", "SOM 111", "SOM 210", "SOM 104",
            "F AVR", "F 113", "Escaler", "Bel 308", "G 306", "SS 101", "Sec B 201A", "B 205", "K 304", "C 109")
PURPOSE_WEIGHTS = (35, 6, 15, 10, 12, 2, 7, 3, 2, 8)      # same order as PURPOSES

# The student demo account (created by reservations/migrations/0001_demo_accounts.py).
STUDENT_USERNAME, STUDENT_NAME = "andrew", "Andrew Zapico"


def username_for(name):
    """The sample account name for a person: "Juan Dela Cruz" -> "juan.delacruz"."""
    parts = name.lower().split()
    return parts[0] + "." + "".join(parts[1:]) if len(parts) > 1 else parts[0]


def _working_day(day, holidays, step=1):
    """``day`` itself if it is a working day, else the next (step=1) or previous (step=-1) one."""
    while not is_working_day(day, holidays):
        day += datetime.timedelta(days=step)
    return day


def _created_at(rng, day, today):
    """A plausible booking time: 4 to 25 days before the event, never in the future."""
    created = day - datetime.timedelta(days=rng.randint(4, 25))
    if created > today:
        created = today
    moment = datetime.datetime.combine(created, datetime.time(rng.randint(8, 17), rng.choice((0, 15, 30, 45))))
    return moment.isoformat(timespec="seconds")


def _random_request(rng, room, day):
    special = room.special
    purpose = rng.choices(PURPOSES, weights=PURPOSE_WEIGHTS)[0]
    if special and purpose == "Class":
        purpose = "Talk / Symposium"
    duration = rng.choice((60, 90, 120, 180)) if purpose != "Class" else rng.choice((60, 90))
    start = rng.randrange(OPENING, CLOSING - duration + 1, 30)
    end = start + duration
    if purpose == "Class" and day.weekday() in CO_CURRICULAR_DAYS and overlaps(
            start, end, CO_CURRICULAR_START, CO_CURRICULAR_END):
        purpose = "Meeting / General Assembly"
    if special:
        low = -(-2 * room.capacity // 3)
        participants = rng.randint(low, room.capacity)
    else:
        participants = rng.randint(min(10, room.capacity), max(min(10, room.capacity), int(room.capacity * .9)))
    if purpose == "Class":
        course = rng.choice(COURSES)
        organization, title = f"{course} class", f"{course} lecture"
    else:
        organization, title = rng.choice(ORGANIZATIONS), rng.choice(TITLES[purpose])
    person = rng.choice(PEOPLE)
    return BookingRequest(room.code, day.isoformat(), hhmm(start), hhmm(end), person,
                          participants, purpose, organization, title, owner=username_for(person))


def build_demo(data_dir, today, seed=30):
    """Return (manager, demo_day) filled with sample bookings around ``today``."""
    rooms = storage.load_rooms(data_dir)
    edges = storage.load_edges(data_dir)
    holidays = storage.load_holidays(data_dir)
    scratch = ReservationManager(rooms, edges, holidays, enforce_lead_time=False)
    rng = random.Random(seed)
    demo_day = earliest_bookable_date(today, scratch.holidays)
    plan = DynamicArray()                      # [created_at, request, status]

    def add(request, created, status=CONFIRMED):
        if scratch.check_conflict(request.room, request.date, request.start, request.end,
                                  record=False).conflict is not None:
            return False
        scratch.import_booking(request, created)
        plan.append([created, request, status])
        return True

    # 1. The proposal's example, on the first bookable day in CTC 102.
    demo_iso = demo_day.isoformat()
    for start, end, who, org, people, purpose, title in (
            ("08:00", "09:30", "Paolo Lim", "MSYS 30 class", 45, "Class", "MSYS 30 lecture"),
            ("10:00", "12:00", "Andrea Villanueva", "Computer Society", 60, "Seminar / Workshop",
             "Intro to Python Workshop"),
            ("13:30", "14:30", "Maria Santos", "Mathematics Society", 35, "Meeting / General Assembly",
             "Officers' Planning Meeting"),
            ("16:00", "17:30", "Gabriel Uy", "Economics Society", 70, "Talk / Symposium", "Career Talk")):
        add(BookingRequest("CTC 102", demo_iso, start, end, who, people, purpose, org, title,
                           owner=username_for(who)),
            _created_at(rng, demo_day, today))

    # 2. The student demo account's own bookings: two coming up, one already
    #    past, and one he cancelled.
    one_day = datetime.timedelta(days=1)
    holiday_table = scratch.holidays             # hash table of holiday dates
    for day, room, start, end, people, purpose, org, title, status in (
            (_working_day(demo_day + one_day, holiday_table), "Sec A 202", "10:00", "11:30", 18,
             "Meeting / General Assembly", "Computer Society", "Officers' Planning Meeting", CONFIRMED),
            (_working_day(demo_day + 3 * one_day, holiday_table), "CTC 105", "13:00", "15:00", 30,
             "Seminar / Workshop", "MSYS 30 class", "Final Project Dry Run", CONFIRMED),
            (_working_day(today - 2 * one_day, holiday_table, step=-1), "F 113", "09:00", "10:00", 6,
             "Others", "MSYS 30 class", "Thesis Consultation", CONFIRMED),
            (_working_day(demo_day + 8 * one_day, holiday_table), "SOM 210", "15:00", "16:30", 20,
             "Others", "MSYS 30 class", "Study Group", CANCELLED)):
        add(BookingRequest(room, day.isoformat(), start, end, STUDENT_NAME, people, purpose, org, title,
                           owner=STUDENT_USERNAME),
            _created_at(rng, day, today), status)

    # 3. Random bookings from two days ago to three weeks ahead.
    day = today - datetime.timedelta(days=2)
    last = today + datetime.timedelta(days=21)
    while day <= last:
        if is_working_day(day, scratch.holidays):
            for code in rng.sample(FEATURED, 5):
                if code == "CTC 102" and day == demo_day:
                    continue
                room = scratch.find_room(code, record=False)
                for _ in range(rng.randint(1, 3)):
                    add(_random_request(rng, room, day), _created_at(rng, day, today))
        day += datetime.timedelta(days=1)

    # 4. A few later bookings were cancelled (the student's own are left as planned).
    for item in plan:
        if (item[1].date > today.isoformat() and item[1].date != demo_iso
                and item[1].owner != STUDENT_USERNAME and rng.random() < 0.06):
            item[2] = CANCELLED

    # 5. Rebuild in the order the bookings were made, so ES numbers follow booking time.
    manager = ReservationManager(rooms, edges, holidays)
    for created, request, status in merge_sort(plan, key=lambda item: item[0]):
        manager.import_booking(request, created, status)

    # 6. Bea Tan is already waiting for the demo room at 1:30-2:00 PM.
    waiting = BookingRequest("CTC 102", demo_iso, "13:30", "14:00", "Bea Tan", 25, "Meeting / General Assembly",
                             "Film Circle", "Officers' Huddle", owner=username_for("Bea Tan"))
    manager.import_waitlist_entry(WaitlistEntry(1, waiting, _created_at(rng, demo_day, today)))
    return manager, demo_day


def write_demo(data_dir, today, seed=30):
    manager, demo_day = build_demo(data_dir, today, seed)
    storage.save_manager(manager, data_dir)
    return manager, demo_day


def write_empty(data_dir):
    rooms = storage.load_rooms(data_dir)
    manager = ReservationManager(rooms, storage.load_edges(data_dir), storage.load_holidays(data_dir))
    storage.save_manager(manager, data_dir)
    return manager
