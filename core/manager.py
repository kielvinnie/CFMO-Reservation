"""
ReservationManager: the one object that ties every structure and algorithm
together. The Django views call only this class.

How a booking request is processed (see ``book``):
    1. Look up the room in the BST directory.                         O(log r)
    2. Check every booking rule (validation.py).
    3. Hash table lookup on "ROOM|DATE" returns that day's k bookings. O(1) avg
    4. Linear search over those k bookings for an overlap.            O(k)
       (Binary search runs on the same sorted day to compare.)        O(log k)
    5a. No overlap: append the record to the dynamic array,           O(1) amortised
        insertion-sort it into the room's day,                         O(k)
        and push a "book" action on the undo stack.                    O(1)
    5b. Overlap: report the clashing booking, the next free slot in
        the same room (binary search) and up to three free rooms in
        the nearest buildings (BFS over the campus graph).
"""

import datetime

from .bst import BinarySearchTree, normalize_key
from .counter import OpCounter
from .dynamic_array import DynamicArray
from .fifo_queue import Queue
from .graph import Graph
from .hash_table import HashTable
from .min_heap import MinHeap
from .models import CANCELLED, CONFIRMED, Reservation, WaitlistEntry
from .searching import linear_search, linear_search_first, lower_bound
from .sorting import insert_sorted, merge_sort, quick_sort
from .stack import Stack
from .timeutil import CLOSING, OPENING, nice_date, overlaps, span
from .validation import RuleViolation, validate_request

SORT_ORDERS = (
    ("datetime", "Date and time", "Merge sort"),
    ("room", "Room", "Merge sort"),
    ("participants", "Participants (largest first)", "Quicksort"),
)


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
        self.linear_comparisons = 0   # proposal algorithm
        self.binary_comparisons = 0   # comparison algorithm
        self.conflict = None          # the clashing Reservation, if any
        self.binary_conflict = None   # what binary search found (must match)

    @property
    def agrees(self):
        return self.conflict is self.binary_conflict


class Suggestion:
    """A free alternative room and how many buildings away it is."""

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
        self.room_lookup = None     # (code, comparisons, found?)
        self.upcoming = None        # (heap size, comparisons)


# ---------------------------------------------------------------------------
# Undo actions (pushed on the undo stack)
# ---------------------------------------------------------------------------
class _BookAction:
    def __init__(self, position, label):
        self.position = position
        self.label = label


class _WaitlistAction:
    def __init__(self, key, before, label):
        self.key = key              # "ROOM|DATE"
        self.before = before        # queue contents before joining (DynamicArray)
        self.label = label


class _CancelAction:
    def __init__(self, position, key, before, served, label):
        self.position = position    # the cancelled record
        self.key = key
        self.before = before        # waitlist before serving (DynamicArray or None)
        self.served = served        # positions booked from the waitlist (DynamicArray)
        self.label = label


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
        self.waitlists = HashTable(16)           # "ROOM|DATE" -> Queue of WaitlistEntry
        self.undo_stack = Stack()
        self.holidays = HashTable(16)
        for day in holidays:
            self.holidays.put(str(day), True)

        # Room directory: sort by code with merge sort, then build a balanced BST.
        pairs = DynamicArray()
        for room in rooms:
            pairs.append((normalize_key(room.code), room))
        pairs = merge_sort(pairs, key=lambda pair: pair[0])
        self.rooms = BinarySearchTree.build_balanced(pairs)

        # Rooms grouped by building, smallest first (stable merge sort keeps A-Z ties).
        self.rooms_by_building = HashTable(32)
        for room in self.rooms.in_order():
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
        for u, v in building_edges:
            self.campus.add_edge(u, v)

        self.next_entry_id = 1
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
        cleaned = str(text).strip().upper().replace("ES", "").replace("-", "").strip()
        return int(cleaned) if cleaned.isdigit() else None

    def get(self, ref):
        """Fetch a reservation by reference in O(1): ES-0007 is array index 6."""
        number = self.parse_ref(ref)
        if number is None or not 1 <= number <= len(self.records):
            return None
        return self.records[number - 1]

    # ================================================================== rooms
    def find_room(self, code, record=True):
        """BST search for a room by code. O(log r) on the balanced tree."""
        counter = OpCounter()
        room = self.rooms.search(code, counter)
        if record:
            self.metrics.room_lookup = (code, counter.count, room is not None)
        return room

    def all_rooms(self):
        """Every room A-Z (in-order traversal). O(r)."""
        return self.rooms.in_order()

    def filter_rooms(self, building="", min_capacity=0):
        return self.rooms.filter_in_order(
            lambda r: (not building or r.building == building) and r.capacity >= (min_capacity or 0))

    def buildings(self):
        """Building names A-Z (merge sort over the graph's vertices)."""
        return merge_sort(self.campus.vertices())

    # ============================================================= day index
    def _day_positions(self, room_code, date):
        return self.day_index.get(self.day_key(room_code, date))

    def _index_insert(self, position):
        """Insertion-sort a confirmed record into its room's day. O(k)."""
        record = self.records[position]
        key = self.day_key(record.room, record.date)
        positions = self.day_index.get(key)
        if positions is None:
            positions = DynamicArray()
            self.day_index.put(key, positions)
        insert_sorted(positions, position, key=lambda p: self.records[p].start)

    def _index_remove(self, position):
        """Take a record out of its room's day (cancel / undo). O(k)."""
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

        Runs the proposal's linear search over the k bookings returned by the
        hash table, and binary search on the same sorted day for comparison.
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

        # Binary search: bookings in a day never overlap each other, so when
        # sorted by start they are also sorted by end. Find the first booking
        # that ends after our start; we clash only if it also starts before our end.
        binary = OpCounter()
        i = lower_bound(len(positions), lambda idx: self.records[positions[idx]].end > start, binary)
        if i < len(positions) and self.records[positions[i]].start < end:
            check.binary_conflict = self.records[positions[i]]
        check.binary_comparisons = binary.count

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

        Binary search jumps to the first booking that ends after ``not_before``
        (O(log k)); from there we walk forward until a gap is long enough.
        Returns (start, end) or None.
        """
        positions = self._day_positions(room_code, date)
        if positions is None:
            positions = DynamicArray()
        cursor = max(not_before, OPENING)
        i = lower_bound(len(positions), lambda idx: self.records[positions[idx]].end > cursor, counter)
        while True:
            next_start = self.records[positions[i]].start if i < len(positions) else CLOSING
            if next_start - cursor >= duration and cursor + duration <= CLOSING:
                return cursor, cursor + duration
            if i >= len(positions):
                return None
            cursor = max(cursor, self.records[positions[i]].end)
            i += 1

    def suggest_same_room(self, room_code, date, start, end):
        """Next free slot of the same length: later that day first, else earlier."""
        duration = end - start
        return (self.next_free_slot(room_code, date, duration, start)
                or self.next_free_slot(room_code, date, duration, OPENING))

    def suggest_alternatives(self, room_code, date, start, end, participants, purpose="", limit=3):
        """Free rooms that fit the group, nearest building first (BFS)."""
        suggestions = DynamicArray()
        origin = self.find_room(room_code, record=False)
        if origin is None:
            return suggestions
        for building, hops in self.campus.bfs(origin.building):
            for room in self.rooms_by_building.get(building, DynamicArray()):
                if room.code == origin.code or room.capacity < participants:
                    continue
                if self.enforce_special_halls and room.special and (
                        purpose == "Class" or participants < -(-2 * room.capacity // 3)):
                    continue
                if self.check_conflict(room.code, date, start, end, record=False).conflict is None:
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
        """Sort results with merge sort (date/time, room) or quicksort (participants)."""
        counter = OpCounter()
        if order == "room":
            label, algorithm = "Room", "Merge sort"
            ordered = merge_sort(results, key=lambda r: (normalize_key(r.room), r.date, r.start), counter=counter)
        elif order == "participants":
            label, algorithm = "Participants", "Quicksort"
            ordered = quick_sort(results, key=lambda r: (-r.participants, r.date, r.start, r.number),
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
        """The next ``limit`` confirmed bookings, using a min-heap. O(n + limit log n).

        With ``owner``, only that account's bookings go into the heap.
        """
        today = str(today)
        pairs = DynamicArray()
        for r in self.records:
            if owner is not None and r.owner != owner:
                continue
            if r.is_active and (r.date > today or (r.date == today and r.end > now_minutes)):
                pairs.append(((r.date, r.start, r.number), r))
        counter = OpCounter()
        heap = MinHeap.heapify(pairs, counter)
        result = DynamicArray()
        while len(result) < limit and not heap.is_empty():
            result.append(heap.pop()[1])
        self.metrics.upcoming = (len(pairs), counter.count)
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

    # ============================================================== waitlists
    def waitlist(self, room_code, date):
        return self.waitlists.get(self.day_key(room_code, date))

    def waitlist_total(self):
        total = 0
        for queue in self.waitlists.values():
            total += len(queue)
        return total

    def all_waitlists(self):
        """Non-empty waitlists as (room, date, queue), ordered by date then room."""
        found = DynamicArray()
        for key, queue in self.waitlists.items():
            if len(queue):
                room, date = key.split("|")
                found.append((room, date, queue))
        return merge_sort(found, key=lambda item: (item[1], normalize_key(item[0])))

    def waitlist_requests_of(self, owner):
        """One account's waiting requests as (entry, place in line, line length), soonest first.

        Walks every queue front to back, so the place in line is simply the
        position reached. O(total waiting) plus a merge sort of the matches.
        """
        found = DynamicArray()
        for queue in self.waitlists.values():
            place = 0
            for entry in queue:
                place += 1
                if entry.request.owner == owner:
                    found.append((entry, place, len(queue)))
        return merge_sort(found, key=lambda item: (item[0].request.date, item[0].request.start,
                                                    normalize_key(item[0].request.room)))

    # =============================================================== commands
    def _validate(self, request, today):
        room = self.find_room(request.room) if request.room else None
        return room, validate_request(
            request, room, today, self.holidays,
            enforce_lead_time=self.enforce_lead_time,
            enforce_special_halls=self.enforce_special_halls,
        )

    def _append(self, request, created_at, from_waitlist=False):
        """Store a new confirmed record and index it. O(1) amortised + O(k)."""
        if request.room:
            room = self.find_room(request.room, record=False)
            if room is not None:
                request.room = room.code          # use the directory's spelling
        record = Reservation(len(self.records) + 1, request, created_at, CONFIRMED, from_waitlist)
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
                next_free=self.suggest_same_room(room.code, request.date, request.start, request.end),
                alternatives=self.suggest_alternatives(room.code, request.date, request.start, request.end,
                                                       request.participants, request.purpose),
            )
        record = self._append(request, now or self.now_text())
        self.undo_stack.push(_BookAction(len(self.records) - 1, f"booking {record.ref}{self._by(record.owner)}"))
        return BookingResult("confirmed", request, reservation=record, check=check)

    @staticmethod
    def _by(owner):
        """Return " by andrew" for undo labels, so an admin can see whose action it was."""
        return f" by {owner}" if owner else ""

    def join_waitlist(self, request, today, now=None):
        """Queue a request whose slot is taken. Returns (entry, errors)."""
        room, errors = self._validate(request, today)
        if len(errors):
            return None, errors
        request.room = room.code
        if self.check_conflict(room.code, request.date, request.start, request.end).conflict is None:
            problems = DynamicArray()
            problems.append(RuleViolation("start", "That slot is free now, so book it directly."))
            return None, problems
        key = self.day_key(room.code, request.date)
        queue = self.waitlists.get(key)
        if queue is None:
            queue = Queue()
            self.waitlists.put(key, queue)
        before = queue.snapshot()
        entry = WaitlistEntry(self.next_entry_id, request, now or self.now_text())
        self.next_entry_id += 1
        queue.enqueue(entry)
        self.undo_stack.push(_WaitlistAction(
            key, before, f"waitlist request for {room.code} on {nice_date(request.date)}{self._by(request.owner)}"))
        return entry, DynamicArray()

    def cancel(self, ref, now=None, by=""):
        """Cancel a booking and serve its waitlist. Returns (record, served bookings).

        ``by`` is the username of whoever cancelled (shown on the undo button).
        """
        record = self.get(ref)
        if record is None:
            raise ReservationError(f"No reservation called {ref}.")
        if not record.is_active:
            raise ReservationError(f"{record.ref} is already cancelled.")
        position = record.number - 1
        record.status = CANCELLED
        self._index_remove(position)

        key = self.day_key(record.room, record.date)
        queue = self.waitlists.get(key)
        before = None if queue is None else queue.snapshot()
        served = self._serve_waitlist(key, now or self.now_text())
        self.undo_stack.push(_CancelAction(position, key, before, served,
                                          f"cancellation of {record.ref}{self._by(by)}"))
        return record, DynamicArray.from_iterable(self.records[p] for p in served)

    def _serve_waitlist(self, key, now):
        """Book every waiting request that now fits, in arrival order.

        Requests that still clash keep their place in line. O(w * k).
        """
        served = DynamicArray()
        queue = self.waitlists.get(key)
        if queue is None or queue.is_empty():
            return served
        still_waiting = Queue()
        while not queue.is_empty():
            entry = queue.dequeue()
            request = entry.request
            if self.check_conflict(request.room, request.date, request.start, request.end,
                                   record=False).conflict is None:
                self._append(request, now, from_waitlist=True)
                served.append(len(self.records) - 1)
            else:
                still_waiting.enqueue(entry)
        self.waitlists.put(key, still_waiting)
        return served

    # ================================================================== undo
    def can_undo(self):
        return not self.undo_stack.is_empty()

    def next_undo_label(self):
        return self.undo_stack.peek().label if self.can_undo() else ""

    def undo(self):
        """Reverse the most recent action. Returns a message, or None if nothing to undo."""
        if not self.can_undo():
            return None
        action = self.undo_stack.pop()

        if isinstance(action, _BookAction):
            # LIFO guarantees this record is still the last one in the array.
            self._index_remove(action.position)
            self.records.pop()
            return f"Undid the {action.label}."

        if isinstance(action, _WaitlistAction):
            self.waitlists.put(action.key, Queue.from_snapshot(action.before))
            return f"Undid the {action.label}."

        if isinstance(action, _CancelAction):
            # Remove bookings made from the waitlist (newest first), restore the
            # waitlist, then reactivate the cancelled booking.
            i = len(action.served) - 1
            while i >= 0:
                self._index_remove(action.served[i])
                self.records.pop()
                i -= 1
            if action.before is not None:
                self.waitlists.put(action.key, Queue.from_snapshot(action.before))
            record = self.records[action.position]
            record.status = CONFIRMED
            self._index_insert(action.position)
            return f"Undid the {action.label}; it is confirmed again."

        raise ReservationError("Unknown action on the undo stack.")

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

    def import_waitlist_entry(self, entry):
        key = self.day_key(entry.request.room, entry.request.date)
        queue = self.waitlists.get(key)
        if queue is None:
            queue = Queue()
            self.waitlists.put(key, queue)
        queue.enqueue(entry)
        if entry.entry_id >= self.next_entry_id:
            self.next_entry_id = entry.entry_id + 1

    def to_state(self):
        """Everything worth saving, as plain data for the JSON file."""
        waitlists = []
        for room, date, queue in self.all_waitlists():
            waitlists.append({"room": room, "date": date,
                              "entries": [entry.to_dict() for entry in queue]})
        return {
            "version": 1,
            "next_entry_id": self.next_entry_id,
            "reservations": [record.to_dict() for record in self.records],
            "waitlists": waitlists,
        }
