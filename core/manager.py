"""
ReservationManager: the one object that ties every structure and algorithm
together. The Django views call only this class.

EagleSpace uses the four from the proposal, plus a campus graph:
    DynamicArray  every reservation record; each room's bookings for a day
    HashTable     "ROOM|DATE" -> that day's bookings; room code -> Room
                  (collisions chained through linked lists)
    Linear search searching records; the conflict check; room filters
    Merge sort    every ordered list (by time, by room, by size, upcoming)
    Graph + BFS   other free rooms, ordered by building hops, when a room is taken

How a booking request is processed (see ``book``), with n reservations and
k bookings in the requested room on the requested day:
    1. Hash table lookup of the room by its code.                O(1) average
    2. Check every booking rule (validation.py).                 O(1)
    3. Hash table lookup on "ROOM|DATE" -> that day's k bookings. O(1) average, O(n) worst
    4. Linear search over those k bookings for an overlap.       O(k)
    5a. No overlap:
        - append the record to the dynamic array                 O(1) amortised, O(n) on a resize
        - add its position to the room's day and merge-sort the
          day back into time order (hash-table index update)     O(k log k)
        The web layer then saves every reservation to JSON:      O(n)
    5b. Overlap: report the clashing booking, plus suggestions that pass
        every booking rule:
        - the next free slot in the same room (linear walk of the sorted
          day, repeated for at most 27 half-hour starts)          O(k)
        - up to three other rooms, fewest building hops first:
          BFS O(V + E), then a rule check and conflict check
          for each of the r rooms looked at                       O(r * k)

So booking is not O(1) or just O(k) overall: a confirmed booking costs
O(k log k) for the index plus O(n) to save the file.
"""

import datetime

from .counter import OpCounter, tick
from .dynamic_array import DynamicArray
from .graph import Graph
from .hash_table import HashTable
from .models import CANCELLED, CONFIRMED, BookingRequest, Building, Reservation
from .searching import linear_search, linear_search_first
from .sorting import merge_sort
from .timeutil import CLOSING, OPENING, SLOT, overlaps, span
from .validation import validate_request

SORT_ORDERS = (
    ("datetime", "Date and time", "Merge sort"),
    ("room", "Room", "Merge sort"),
    ("participants", "Participants (largest first)", "Merge sort"),
)


def normalize_key(code):
    """Room codes are compared case-insensitively and with single spaces."""
    return " ".join(str(code).split()).casefold()


class ReservationError(Exception):
    """Raised when a command cannot be carried out (e.g. cancelling twice)."""


# ---------------------------------------------------------------------------
# Small result objects returned to the web layer
# ---------------------------------------------------------------------------
class ConflictCheck:
    """What the conflict check found, with the work each algorithm did."""

    def __init__(self, room, date, start, end):
        self.room, self.date, self.start, self.end = room, date, start, end
        self.day_size = 0             # k: bookings that room has that day
        self.hash_probes = 0          # entries compared inside the hash bucket
        self.linear_comparisons = 0   # bookings the linear search looked at
        self.conflict = None          # the clashing Reservation, if any


class Suggestion:
    """A free alternative room and how many building hops (graph links) away it is."""

    __slots__ = ("room", "hops")

    def __init__(self, room, hops):
        self.room = room
        self.hops = hops


class BookingResult:
    """Outcome of ``ReservationManager.book``: confirmed, conflict, or invalid."""

    def __init__(self, status, request, reservation=None, errors=None, check=None,
                 next_free=None, alternatives=None):
        self.status = status                    # "confirmed" | "conflict" | "invalid"
        self.request = request
        self.reservation = reservation
        self.errors = errors if errors is not None else DynamicArray()
        self.check = check
        self.next_free = next_free              # (start, end) in the same room, or None
        self.alternatives = alternatives if alternatives is not None else DynamicArray()

    @property
    def ok(self):
        return self.status == "confirmed"

    @property
    def conflict(self):
        return self.check.conflict if self.check else None


class Metrics:
    """The last operation of each kind, shown on the Under the Hood page."""

    def __init__(self):
        self.search = None          # (description, records checked, matches found)
        self.sort = None            # (algorithm, label, comparisons, size)
        self.conflict = None        # ConflictCheck
        self.room_lookup = None     # (code, entries compared in the bucket, found?)
        self.upcoming = None        # (bookings still to come, comparisons to sort them)


# ---------------------------------------------------------------------------
# The manager
# ---------------------------------------------------------------------------
class ReservationManager:
    """Owns the data structures and runs every algorithm EagleSpace uses."""

    def __init__(self, rooms, building_edges=(), holidays=(), *,
                 enforce_lead_time=True, enforce_special_halls=True):
        self.enforce_lead_time = enforce_lead_time
        self.enforce_special_halls = enforce_special_halls

        # Proposal structures
        self.records = DynamicArray(16)          # every reservation, by position
        self.day_index = HashTable(64)           # "ROOM|DATE" -> DynamicArray of positions, by start

        # Supporting structures
        self.holidays = HashTable(16)
        for day in holidays:
            self.holidays.put(str(day), True)

        # Room directory: a hash table keyed by room code for O(1) lookups,
        # and the same rooms in a dynamic array, merge-sorted A-Z for listing.
        self.room_index = HashTable(64)          # normalised code -> Room
        listing = DynamicArray()
        for room in rooms:
            self.room_index.put(normalize_key(room.code), room)
            listing.append(room)
        self.rooms = merge_sort(listing, key=lambda r: normalize_key(r.code))

        # Rooms grouped by building, smallest first (stable merge sort keeps A-Z ties).
        self.rooms_by_building = HashTable(32)
        for room in self.rooms:
            group = self.rooms_by_building.get(room.building)
            if group is None:
                group = DynamicArray()
                self.rooms_by_building.put(room.building, group)
            group.append(room)
        for building in DynamicArray.from_iterable(self.rooms_by_building.keys()):
            group = self.rooms_by_building.get(building)
            self.rooms_by_building.put(building, merge_sort(group, key=lambda r: r.capacity))

        # Campus graph: every building is a vertex; edges join neighbours.
        self.campus = Graph()
        for building in self.rooms_by_building.keys():
            self.campus.add_vertex(building)
        for edge in building_edges:
            self.campus.add_edge(edge[0], edge[1])   # (u, v) or (u, v, metres)

        self.places = HashTable(32)              # building code -> Building (name, map position)
        self.metrics = Metrics()

    # ================================================================ helpers
    @staticmethod
    def day_key(room_code, date):
        return f"{room_code}|{date}"

    @staticmethod
    def now_text():
        return datetime.datetime.now().isoformat(timespec="seconds")

    def __len__(self):
        return len(self.records)

    @staticmethod
    def parse_ref(text):
        """Turn "ES-0007", "es7" or "7" into the number 7 (None if invalid)."""
        cleaned = str(text).strip().upper()
        if cleaned.startswith("ES"):
            cleaned = cleaned[2:]
            if cleaned.startswith("-"):
                cleaned = cleaned[1:]
        return int(cleaned) if cleaned.isascii() and cleaned.isdigit() else None

    def get(self, ref):
        """Fetch a reservation by reference in O(1): ES-0007 is array index 6."""
        number = self.parse_ref(ref)
        if number is None or not 1 <= number <= len(self.records):
            return None
        return self.records[number - 1]

    # ================================================================== rooms
    def find_room(self, code, record=True):
        """Hash table lookup of a room by code. O(1) on average."""
        room = self.room_index.get(normalize_key(code))
        if record:
            self.metrics.room_lookup = (code, self.room_index.last_probes, room is not None)
        return room

    def all_rooms(self):
        """Every room A-Z (merge-sorted once when the manager is built)."""
        return self.rooms.copy()

    def filter_rooms(self, building="", min_capacity=0):
        """Linear search over the A-Z room list. O(r)."""
        return linear_search(
            self.rooms,
            lambda r: (not building or r.building == building) and r.capacity >= (min_capacity or 0))

    def buildings(self):
        """Building names A-Z (merge sort over the graph's vertices)."""
        return merge_sort(self.campus.vertices())

    # ============================================================= day index
    def _day_positions(self, room_code, date):
        return self.day_index.get(self.day_key(room_code, date))

    def _index_insert(self, position):
        """Add a confirmed record to its room's day, kept in start-time order.

        The position is appended to the day's dynamic array, then the day is
        merge-sorted by start time and stored back under "ROOM|DATE".
        O(k log k) for the k bookings that room has that day.
        """
        record = self.records[position]
        key = self.day_key(record.room, record.date)
        positions = self.day_index.get(key)
        if positions is None:
            positions = DynamicArray()
        positions.append(position)
        self.day_index.put(key, merge_sort(positions, key=lambda p: self.records[p].start))

    def _index_remove(self, position):
        """Take a record out of its room's day (cancel). O(k)."""
        record = self.records[position]
        positions = self._day_positions(record.room, record.date)
        if positions is None:
            return
        for i in range(len(positions)):
            if positions[i] == position:
                positions.remove_at(i)
                return

    def day_schedule(self, room_code, date):
        """A room's confirmed bookings for one day, earliest first."""
        schedule = DynamicArray()
        positions = self._day_positions(room_code, date)
        if positions is not None:
            for p in positions:
                schedule.append(self.records[p])
        return schedule

    # ========================================================== conflict check
    def check_conflict(self, room_code, date, start, end, record=True):
        """Find a booking that overlaps [start, end) in this room on this day.

        The hash table returns the k bookings for "ROOM|DATE" in O(1) on
        average; linear search then checks each of them for an overlap, O(k).
        """
        check = ConflictCheck(room_code, date, start, end)
        positions = self._day_positions(room_code, date)
        check.hash_probes = self.day_index.last_probes
        if positions is None or len(positions) == 0:
            if record:
                self.metrics.conflict = check
            return check
        check.day_size = len(positions)

        # Linear search (proposal): first booking that overlaps.
        linear = OpCounter()
        found = linear_search_first(
            positions,
            lambda p: overlaps(start, end, self.records[p].start, self.records[p].end),
            linear,
        )
        check.conflict = None if found is None else self.records[found]
        check.linear_comparisons = linear.count

        if record:
            self.metrics.conflict = check
        return check

    def free_gaps(self, room_code, date):
        """Free stretches between OPENING and CLOSING, walking the sorted day. O(k)."""
        gaps = DynamicArray()
        cursor = OPENING
        for booking in self.day_schedule(room_code, date):
            if booking.start > cursor:
                gaps.append((cursor, booking.start))
            if booking.end > cursor:
                cursor = booking.end
        if cursor < CLOSING:
            gaps.append((cursor, CLOSING))
        return gaps

    def next_free_slot(self, room_code, date, duration, not_before=OPENING, counter=None):
        """First free slot of ``duration`` minutes starting at or after ``not_before``.

        Walks the room's day (already sorted by start time) from the front,
        keeping a cursor at the end of the last booking passed, until a gap
        is long enough. O(k). Returns (start, end) or None.
        """
        cursor = max(not_before, OPENING)
        for booking in self.day_schedule(room_code, date):
            tick(counter)
            if booking.end <= cursor:
                continue                              # already over by the cursor
            if booking.start - cursor >= duration:
                break                                 # the gap before this booking fits
            cursor = booking.end
        if cursor + duration <= CLOSING:
            return cursor, cursor + duration
        return None

    def _allowed(self, request, room, start, end, today):
        """Would ``request``, moved to ``room`` at ``start``-``end``, pass every booking rule?

        Suggestions go through the same validation as a new booking, so the
        system never offers a slot it would then refuse (for example a class
        during the Tuesday/Friday co-curricular hour). O(1).
        """
        candidate = BookingRequest(room.code, request.date, start, end, request.requester,
                                   request.participants, request.purpose, request.organization,
                                   request.title, request.owner)
        problems = validate_request(candidate, room, today, self.holidays,
                                    enforce_lead_time=self.enforce_lead_time and today is not None,
                                    enforce_special_halls=self.enforce_special_halls)
        return len(problems) == 0

    def suggest_same_room(self, request, today=None):
        """The next slot of the same length in the same room that passes every rule.

        Later that day first, then earlier. Each candidate comes from
        ``next_free_slot`` (a linear walk of the room's day, O(k)); a candidate
        that breaks a rule is skipped and the walk resumes half an hour later.
        There are at most 27 half-hour starts in a day, so this is O(k) per
        candidate and O(27k) = O(k) overall. Returns (start, end) or None.
        """
        room = self.find_room(request.room, record=False)
        if room is None:
            return None
        duration = request.end - request.start
        for first, last in ((request.start, CLOSING), (OPENING, request.start)):
            cursor = first
            while cursor < last:
                slot = self.next_free_slot(room.code, request.date, duration, cursor)
                if slot is None or slot[0] >= last:
                    break
                if self._allowed(request, room, slot[0], slot[1], today):
                    return slot
                cursor = slot[0] + SLOT
        return None

    def suggest_alternatives(self, request, today=None, limit=3):
        """Up to ``limit`` other rooms free at the same time, fewest building hops first.

        BFS over the campus graph lists buildings by the number of links
        (hops) from the requested room's building: its own building first
        (0 hops), then its neighbours (1 hop), and so on. This is the order of
        hops, not of metres or walking time. BFS itself is O(V + E).

        Each room in those buildings is then checked: it must pass every
        booking rule (capacity, special halls, ...) and have no overlapping
        booking (hash lookup + linear search, O(k)). With r rooms checked,
        the whole search is O(V + E + r * k).
        """
        suggestions = DynamicArray()
        origin = self.find_room(request.room, record=False)
        if origin is None:
            return suggestions
        for building, hops in self.campus.bfs(origin.building):
            for room in self.rooms_by_building.get(building, DynamicArray()):
                if room.code == origin.code:
                    continue
                if not self._allowed(request, room, request.start, request.end, today):
                    continue
                if self.check_conflict(room.code, request.date, request.start, request.end,
                                       record=False).conflict is None:
                    suggestions.append(Suggestion(room, hops))
                    if len(suggestions) == limit:
                        return suggestions
        return suggestions

    # ======================================================= search and sort
    def search(self, room="", date="", requester="", status="", owner=None):
        """Linear search over every record for the given criteria. O(n).

        ``owner`` (a username) keeps only that account's bookings; students
        only ever search with their own username.
        """
        wanted_room = normalize_key(room) if room else ""
        wanted_requester = requester.strip().casefold() if requester else ""

        def matches(r):
            if owner is not None and r.owner != owner:
                return False
            if wanted_room and normalize_key(r.room) != wanted_room:
                return False
            if date and r.date != date:
                return False
            if status and r.status != status:
                return False
            if wanted_requester and wanted_requester not in r.requester.casefold() \
                    and wanted_requester not in r.organization.casefold():
                return False
            return True

        counter = OpCounter()
        results = linear_search(self.records, matches, counter)
        description = ""
        for label, value in (("account", owner), ("room", room), ("date", date), ("requester", requester),
                             ("status", status)):
            if value:
                description += (", " if description else "by ") + label
        self.metrics.search = (description or "all records", counter.count, len(results))
        return results

    def sort(self, results, order="datetime"):
        """Sort results with merge sort by date/time, room, or participants. O(n log n)."""
        counter = OpCounter()
        if order == "room":
            label, algorithm = "Room", "Merge sort"
            ordered = merge_sort(results, key=lambda r: (normalize_key(r.room), r.date, r.start), counter=counter)
        elif order == "participants":
            label, algorithm = "Participants", "Merge sort"
            ordered = merge_sort(results, key=lambda r: (-r.participants, r.date, r.start, r.number),
                                 counter=counter)
        else:
            label, algorithm = "Date and time", "Merge sort"
            ordered = merge_sort(results, key=lambda r: (r.date, r.start, normalize_key(r.room)), counter=counter)
        self.metrics.sort = (algorithm, label, counter.count, len(results))
        return ordered

    def bookings_on(self, date):
        """Confirmed bookings on one date, in time order."""
        return self.sort(self.search(date=date, status=CONFIRMED), "datetime")

    def upcoming(self, today, now_minutes=0, limit=5, owner=None):
        """The next ``limit`` confirmed bookings.

        Linear search keeps the bookings that haven't finished yet (only that
        account's, with ``owner``); merge sort puts them in date and time
        order; the first ``limit`` are returned. O(n + u log u) for u upcoming.
        """
        today = str(today)
        later = linear_search(
            self.records,
            lambda r: (owner is None or r.owner == owner) and r.is_active
            and (r.date > today or (r.date == today and r.end > now_minutes)))
        counter = OpCounter()
        ordered = merge_sort(later, key=lambda r: (r.date, r.start, r.number), counter=counter)
        result = DynamicArray()
        for r in ordered:
            if len(result) == limit:
                break
            result.append(r)
        self.metrics.upcoming = (len(later), counter.count)
        return result

    def counts(self, owner=None):
        """(confirmed, cancelled) for everyone, or for one account."""
        confirmed = cancelled = 0
        for r in self.records:
            if owner is not None and r.owner != owner:
                continue
            if r.is_active:
                confirmed += 1
            else:
                cancelled += 1
        return confirmed, cancelled

    def bookings_by_owner(self):
        """One pass over the records, tallied in a hash table. O(n).

        Returns a HashTable: username -> [confirmed, cancelled]. The Accounts
        page then looks up each account in O(1) instead of searching the
        records once per account.
        """
        tally = HashTable(16)
        for r in self.records:
            if not r.owner:
                continue
            counts = tally.get(r.owner)
            if counts is None:
                counts = [0, 0]
                tally.put(r.owner, counts)
            counts[0 if r.is_active else 1] += 1
        return tally

    # ============================================================ campus map
    def building(self, code):
        """The Building for ``code`` (falls back to the bare code). O(1) average."""
        return self.places.get(code) or Building(code)

    # =============================================================== commands
    def _validate(self, request, today):
        room = self.find_room(request.room) if request.room else None
        return room, validate_request(
            request, room, today, self.holidays,
            enforce_lead_time=self.enforce_lead_time,
            enforce_special_halls=self.enforce_special_halls,
        )

    def _append(self, request, created_at):
        """Store a new confirmed record and index it.

        Appending to the dynamic array is O(1) amortised (O(n) when it has to
        double); updating the hash-table index merge-sorts the room's day,
        O(k log k). Total: O(k log k) amortised.
        """
        if request.room:
            room = self.find_room(request.room, record=False)
            if room is not None:
                request.room = room.code          # use the directory's spelling
        record = Reservation(len(self.records) + 1, request, created_at, CONFIRMED)
        self.records.append(record)
        self._index_insert(len(self.records) - 1)
        return record

    def book(self, request, today, now=None):
        """Try to book ``request``. Returns a BookingResult."""
        room, errors = self._validate(request, today)
        if len(errors):
            return BookingResult("invalid", request, errors=errors)
        request.room = room.code
        check = self.check_conflict(room.code, request.date, request.start, request.end)
        if check.conflict is not None:
            return BookingResult(
                "conflict", request, check=check,
                next_free=self.suggest_same_room(request, today),
                alternatives=self.suggest_alternatives(request, today),
            )
        record = self._append(request, now or self.now_text())
        return BookingResult("confirmed", request, reservation=record, check=check)

    def cancel(self, ref):
        """Cancel a booking so its slot is free again. Returns the record.

        The record stays in the array (marked cancelled), so reference numbers
        never shift.
        """
        record = self.get(ref)
        if record is None:
            raise ReservationError(f"No reservation called {ref}.")
        if not record.is_active:
            raise ReservationError(f"{record.ref} is already cancelled.")
        position = record.number - 1
        record.status = CANCELLED
        self._index_remove(position)
        return record

    # ======================================================== loading/saving
    def import_reservation(self, record):
        """Load a stored record as-is (used when reading the JSON file)."""
        record.number = len(self.records) + 1
        self.records.append(record)
        if record.is_active:
            if self.check_conflict(record.room, record.date, record.start, record.end,
                                   record=False).conflict is not None:
                record.status = CANCELLED          # corrupt file: keep the record, don't double-book
                return False
            self._index_insert(len(self.records) - 1)
        return True

    def import_booking(self, request, created_at, status=CONFIRMED):
        """Add a booking without the lead-time rules (seed data). Overlaps are refused."""
        if status == CONFIRMED and self.check_conflict(
                request.room, request.date, request.start, request.end, record=False).conflict is not None:
            raise ReservationError(f"{request.room} is already booked at {span(request.start, request.end)}.")
        record = self._append(request, created_at)
        if status != CONFIRMED:
            record.status = status
            self._index_remove(record.number - 1)
        return record

    def to_state(self):
        """Everything worth saving, as plain data for the JSON file."""
        return {
            "version": 2,
            "reservations": [record.to_dict() for record in self.records],
        }
