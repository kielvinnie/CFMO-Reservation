"""Shared fixtures for the core tests: a small campus with a fixed 'today'."""

import datetime

from core.manager import ReservationManager
from core.models import BookingRequest, Room

TODAY = datetime.date(2026, 11, 18)      # a Wednesday
DAY = "2026-11-25"                       # a Wednesday, well past the 3-working-day rule


def small_campus(**options):
    """Six rooms in four buildings: CTC - SOM - Faura - Sec A in a line."""
    rooms = [
        Room("CTC 102", "CTC", "Classroom", 80),
        Room("CTC 103", "CTC", "Classroom", 50),
        Room("SOM 104", "SOM", "Classroom", 22),
        Room("SOM 111", "SOM", "Case Study Room", 98, name="Ching Tan Room", special=True),
        Room("F 113", "Faura", "Classroom", 50),
        Room("Sec A 202", "Sec A", "Seminar Room", 50),
    ]
    edges = [("CTC", "SOM"), ("SOM", "Faura"), ("Faura", "Sec A")]
    return ReservationManager(rooms, edges, holidays=["2026-11-30"], **options)


def request(room="CTC 102", date=DAY, start="13:30", end="14:30", requester="Juan Dela Cruz",
            participants=30, purpose="Meeting / General Assembly", organization="MSYS 30 class", **extra):
    return BookingRequest(room, date, start, end, requester, participants, purpose, organization, **extra)


def book(manager, **fields):
    """Book and assert it was confirmed; return the Reservation."""
    result = manager.book(request(**fields), TODAY)
    assert result.ok, (result.status, [e.message for e in result.errors])
    return result.reservation
