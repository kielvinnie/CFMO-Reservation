"""Tests for the ReservationManager: conflicts, rules, waitlists, undo and storage."""

import datetime
import json
import os
import random
import shutil
import tempfile
import unittest

from core import storage
from core.models import CANCELLED, CONFIRMED, BookingRequest
from core.timeutil import hhmm, to_minutes

from .helpers import DAY, TODAY, book, request, small_campus


class ConflictTests(unittest.TestCase):
    def setUp(self):
        self.m = small_campus()
        self.existing = book(self.m, start="13:00", end="15:00")

    def status(self, **fields):
        return self.m.book(request(**fields), TODAY).status

    def test_overlaps_are_refused(self):
        cases = {
            "partial overlap at the start": ("12:30", "13:30"),
            "partial overlap at the end": ("14:30", "15:30"),
            "inside": ("13:30", "14:30"),
            "covering": ("12:30", "15:30"),
            "exactly the same": ("13:00", "15:00"),
        }
        for name, (start, end) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.status(start=start, end=end), "conflict")

    def test_back_to_back_is_allowed_on_both_sides(self):
        self.assertEqual(self.status(start="12:00", end="13:00"), "confirmed")
        self.assertEqual(self.status(start="15:00", end="16:00"), "confirmed")

    def test_other_room_or_other_date_is_fine(self):
        self.assertEqual(self.status(room="CTC 103"), "confirmed")
        self.assertEqual(self.status(date="2026-11-26"), "confirmed")

    def test_conflict_names_the_clashing_booking(self):
        result = self.m.book(request(start="14:00", end="15:00"), TODAY)
        self.assertEqual(result.conflict.ref, self.existing.ref)
        self.assertEqual(result.check.day_size, 1)

    def test_cancelled_booking_does_not_block(self):
        self.m.cancel(self.existing.ref)
        self.assertEqual(self.status(start="13:00", end="15:00"), "confirmed")

    def test_linear_and_binary_search_always_agree(self):
        rng = random.Random(30)
        m = small_campus(enforce_lead_time=False)
        for _ in range(1000):
            start = rng.randrange(450, 1230, 30)
            end = min(1260, start + rng.choice([30, 60, 90, 120]))
            m.book(request(start=hhmm(start), end=hhmm(end)), TODAY)
        for _ in range(1000):
            start = rng.randrange(450, 1230, 30)
            end = min(1260, start + rng.choice([30, 60, 90]))
            check = m.check_conflict("CTC 102", DAY, start, end)
            self.assertIs(check.conflict, check.binary_conflict)


class SuggestionTests(unittest.TestCase):
    def test_proposal_example_next_free_slot(self):
        # Room booked 1:30-2:30; a request for 2:00-3:00 should be offered 2:30-3:30.
        m = small_campus()
        book(m, start="13:30", end="14:30")
        book(m, start="16:00", end="17:00")
        result = m.book(request(start="14:00", end="15:00"), TODAY)
        self.assertEqual(result.next_free, (to_minutes("14:30"), to_minutes("15:30")))

    def test_alternatives_are_nearest_first_and_fit_the_group(self):
        m = small_campus()
        book(m, start="13:30", end="14:30", participants=40)
        result = m.book(request(start="13:30", end="14:30", participants=40), TODAY)
        codes = [s.room.code for s in result.alternatives]
        self.assertEqual(codes[0], "CTC 103")           # same building, 0 hops
        self.assertNotIn("SOM 104", codes)              # only holds 22
        self.assertNotIn("SOM 111", codes)              # special hall: 40 < two-thirds of 98
        self.assertEqual([s.hops for s in result.alternatives], sorted(s.hops for s in result.alternatives))

    def test_no_alternatives_when_everything_is_booked(self):
        m = small_campus()
        for code in ("CTC 102", "CTC 103", "SOM 104", "F 113", "Sec A 202"):
            book(m, room=code, participants=20)
        result = m.book(request(participants=20), TODAY)
        self.assertEqual(len(result.alternatives), 0)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.m = small_campus()

    def fields_with_errors(self, today=TODAY, **fields):
        result = self.m.book(request(**fields), today)
        self.assertEqual(result.status, "invalid")
        return {error.field for error in result.errors}

    def test_required_fields(self):
        self.assertIn("requester", self.fields_with_errors(requester=""))
        self.assertEqual(self.fields_with_errors(organization="  "), {"organization"})
        self.assertEqual(self.m.book(request(title=""), TODAY).status, "confirmed")    # title is optional

    def test_unknown_room(self):
        self.assertEqual(self.fields_with_errors(room="XYZ 999"), {"room"})

    def test_times(self):
        self.assertIn("end", self.fields_with_errors(start="15:00", end="14:00"))
        self.assertIn("start", self.fields_with_errors(start="06:00", end="07:00"))     # before 7:30
        self.assertIn("start", self.fields_with_errors(start="20:30", end="21:30"))     # after 9:00 PM
        self.assertIn("start", self.fields_with_errors(start="13:15", end="14:15"))     # not 30-min steps

    def test_capacity(self):
        self.assertEqual(self.fields_with_errors(participants=81), {"participants"})
        self.assertEqual(self.fields_with_errors(participants=0), {"participants"})

    def test_three_clear_working_days(self):
        monday = datetime.date(2026, 11, 23)
        self.assertEqual(self.m.book(request(date="2026-11-27"), monday).status, "confirmed")  # Friday: OK
        self.assertEqual(self.fields_with_errors(today=monday, date="2026-11-26"), {"date"})   # Thursday: too soon

    def test_sundays_and_holidays_do_not_count(self):
        wednesday = datetime.date(2026, 11, 25)
        # Thu, Fri, Sat count; Sun 29 and Mon 30 (Bonifacio Day) don't -> Tue Dec 1 is the earliest.
        self.assertEqual(self.m.book(request(date="2026-12-01"), wednesday).status, "confirmed")
        self.assertEqual(self.fields_with_errors(today=wednesday, date="2026-11-30"), {"date"})

    def test_at_most_one_month_ahead(self):
        self.assertEqual(self.fields_with_errors(date="2026-12-19"), {"date"})

    def test_co_curricular_hour(self):
        tuesday = "2026-11-24"
        self.assertEqual(self.fields_with_errors(date=tuesday, start="17:00", end="18:00", purpose="Class"),
                         {"purpose"})
        self.assertEqual(self.m.book(request(date=tuesday, start="17:00", end="18:00"), TODAY).status,
                         "confirmed")      # a meeting is fine

    def test_special_hall_rules(self):
        self.assertIn("participants", self.fields_with_errors(room="SOM 111", participants=50))
        self.assertIn("purpose", self.fields_with_errors(room="SOM 111", participants=70, purpose="Class"))
        self.assertEqual(self.m.book(request(room="SOM 111", participants=70), TODAY).status, "confirmed")


class WaitlistAndUndoTests(unittest.TestCase):
    def setUp(self):
        self.m = small_campus()
        self.first = book(self.m, start="13:30", end="14:30")

    def test_join_waitlist_needs_a_clash(self):
        entry, errors = self.m.join_waitlist(request(start="15:00", end="16:00"), TODAY)
        self.assertIsNone(entry)
        self.assertEqual(len(errors), 1)

    def test_cancel_serves_waitlist_first_come_first_served(self):
        ana, _ = self.m.join_waitlist(request(requester="Ana", start="13:30", end="14:30"), TODAY)
        ben, _ = self.m.join_waitlist(request(requester="Ben", start="13:30", end="14:30"), TODAY)
        cara, _ = self.m.join_waitlist(request(requester="Cara", start="14:00", end="15:00"), TODAY)
        record, served = self.m.cancel(self.first.ref)
        self.assertEqual(record.status, CANCELLED)
        # Ana was first and fits; Ben now clashes with Ana; Cara clashes with Ana too.
        self.assertEqual([r.requester for r in served], ["Ana"])
        self.assertTrue(served[0].from_waitlist)
        queue = self.m.waitlist("CTC 102", DAY)
        self.assertEqual([e.request.requester for e in queue], ["Ben", "Cara"])

    def test_undo_booking(self):
        second = book(self.m, start="15:00", end="16:00")
        self.assertIn(second.ref, self.m.undo())
        self.assertEqual(len(self.m.records), 1)
        self.assertEqual(self.m.check_conflict("CTC 102", DAY, 900, 960).conflict, None)

    def test_undo_cancel_restores_booking_and_waitlist(self):
        self.m.join_waitlist(request(requester="Ana"), TODAY)
        self.m.cancel(self.first.ref)
        self.assertEqual(len(self.m.records), 2)          # Ana was booked from the waitlist
        self.m.undo()
        self.assertEqual(len(self.m.records), 1)
        self.assertEqual(self.first.status, CONFIRMED)
        self.assertEqual([e.request.requester for e in self.m.waitlist("CTC 102", DAY)], ["Ana"])
        self.assertIs(self.m.check_conflict("CTC 102", DAY, 810, 870).conflict, self.first)

    def test_undo_waitlist_join_and_empty_undo(self):
        self.m.join_waitlist(request(requester="Ana"), TODAY)
        self.m.undo()
        self.assertEqual(len(self.m.waitlist("CTC 102", DAY)), 0)
        self.m.undo()                                     # undoes the first booking
        self.assertIsNone(self.m.undo())

    def test_cannot_cancel_twice(self):
        from core.manager import ReservationError
        self.m.cancel(self.first.ref)
        with self.assertRaises(ReservationError):
            self.m.cancel(self.first.ref)


class SearchSortAndHeapTests(unittest.TestCase):
    def setUp(self):
        self.m = small_campus()
        book(self.m, room="CTC 102", date="2026-11-26", start="09:00", end="10:00", requester="Ana", participants=10)
        book(self.m, room="F 113", date="2026-11-25", start="15:00", end="16:00", requester="Ben", participants=40)
        book(self.m, room="CTC 103", date="2026-11-25", start="08:00", end="09:00", requester="ana reyes",
             participants=25)

    def test_get_by_reference_variants(self):
        self.assertEqual(self.m.get("ES-0002").requester, "Ben")
        self.assertEqual(self.m.get("es2").requester, "Ben")
        self.assertEqual(self.m.get("2").requester, "Ben")
        self.assertIsNone(self.m.get("ES-0099"))

    def test_search(self):
        self.assertEqual(len(self.m.search(room="ctc 102")), 1)
        self.assertEqual(len(self.m.search(date="2026-11-25")), 2)
        self.assertEqual(len(self.m.search(requester="ANA")), 2)           # case-insensitive, partial
        self.assertEqual(self.m.metrics.search[1], 3)                       # checked all 3 records

    def test_sort_orders(self):
        results = self.m.search()
        by_time = [r.requester for r in self.m.sort(results, "datetime")]
        self.assertEqual(by_time, ["ana reyes", "Ben", "Ana"])
        by_room = [r.room for r in self.m.sort(results, "room")]
        self.assertEqual(by_room, ["CTC 102", "CTC 103", "F 113"])
        by_size = [r.participants for r in self.m.sort(results, "participants")]
        self.assertEqual(by_size, [40, 25, 10])

    def test_upcoming_uses_heap_order_and_skips_past_and_cancelled(self):
        self.m.cancel("ES-0001")
        upcoming = self.m.upcoming("2026-11-25", now_minutes=to_minutes("10:00"))
        self.assertEqual([r.ref for r in upcoming], ["ES-0002"])   # ES-0003 already ended at 9:00


class AccountOwnershipTests(unittest.TestCase):
    """Each booking remembers the account that made it (its owner)."""

    def setUp(self):
        self.m = small_campus()
        self.mine = book(self.m, room="CTC 102", start="09:00", end="10:00", owner="andrew")
        self.later = book(self.m, room="F 113", date="2026-11-26", start="15:00", end="16:00", owner="andrew")
        self.theirs = book(self.m, room="CTC 103", start="08:00", end="09:00", owner="bea")
        self.walk_in = book(self.m, room="SOM 104", start="10:00", end="11:00", participants=20)

    def test_owner_is_copied_onto_the_reservation(self):
        self.assertEqual(self.mine.owner, "andrew")
        self.assertEqual(self.walk_in.owner, "")
        self.assertEqual(self.mine.as_request().owner, "andrew")
        self.assertNotIn("owner", self.mine.as_request().form_data())   # never a form field

    def test_search_by_owner(self):
        self.assertEqual([r.ref for r in self.m.search(owner="andrew")], [self.mine.ref, self.later.ref])
        self.assertEqual(len(self.m.search(owner="nobody")), 0)
        self.assertEqual(len(self.m.search()), 4)                       # no owner filter: everyone
        self.assertEqual(self.m.metrics.search[1], 4)                   # still a full linear scan

    def test_upcoming_and_counts_by_owner(self):
        self.m.cancel(self.later.ref)
        self.assertEqual([r.ref for r in self.m.upcoming(TODAY, owner="andrew")], [self.mine.ref])
        self.assertEqual(self.m.counts(owner="andrew"), (1, 1))
        self.assertEqual(self.m.counts(), (3, 1))

    def test_bookings_by_owner_tallies_in_one_pass(self):
        self.m.cancel(self.later.ref)
        tally = self.m.bookings_by_owner()
        self.assertEqual(tally.get("andrew"), [1, 1])
        self.assertEqual(tally.get("bea"), [1, 0])
        self.assertIsNone(tally.get(""))                                # walk-ins have no account

    def test_waitlist_requests_of_an_account(self):
        self.m.join_waitlist(request(room="CTC 102", start="09:00", end="10:00", owner="bea"), TODAY)
        self.m.join_waitlist(request(room="CTC 102", start="09:30", end="10:30", owner="andrew"), TODAY)
        self.m.join_waitlist(request(room="CTC 103", start="08:00", end="08:30", owner="andrew"), TODAY)
        found = [(entry.request.room, place, length) for entry, place, length in
                 self.m.waitlist_requests_of("andrew")]
        self.assertEqual(found, [("CTC 103", 1, 1), ("CTC 102", 2, 2)])  # soonest first; 2nd in CTC 102's line

    def test_undo_label_names_the_account(self):
        self.assertEqual(self.m.next_undo_label(), f"booking {self.walk_in.ref}")
        book(self.m, room="CTC 103", start="13:00", end="14:00", owner="andrew")
        self.assertTrue(self.m.next_undo_label().endswith("by andrew"))
        self.m.cancel(self.mine.ref, by="admin1")
        self.assertEqual(self.m.next_undo_label(), f"cancellation of {self.mine.ref} by admin1")


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        source = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
        for name in ("rooms.json", "buildings.json", "holidays.json"):
            shutil.copy(os.path.join(source, name), self.folder)

    def tearDown(self):
        shutil.rmtree(self.folder)

    def test_save_and_load_round_trip(self):
        m, warnings = storage.build_manager(self.folder)
        self.assertEqual(len(warnings), 0)
        self.assertEqual(len(m.rooms), 127)
        m.book(BookingRequest("CTC 102", DAY, "13:30", "14:30", "Ana", 20, "Class", "MSYS 30 class",
                              owner="ana"), TODAY)
        m.join_waitlist(BookingRequest("CTC 102", DAY, "13:30", "14:30", "Ben", 20, "Class", "MSYS 30 class",
                                       owner="ben"), TODAY)
        m.book(BookingRequest("SOM 210", DAY, "09:00", "10:00", "Cara", 20, "Class", "CSCI 22 class"), TODAY)
        m.cancel("ES-0002")
        storage.save_manager(m, self.folder)

        loaded, warnings = storage.build_manager(self.folder)
        self.assertEqual(len(warnings), 0)
        self.assertEqual([r.ref for r in loaded.records], ["ES-0001", "ES-0002"])
        self.assertEqual(loaded.get("ES-0002").status, CANCELLED)
        self.assertIsNotNone(loaded.check_conflict("CTC 102", DAY, 840, 900).conflict)
        self.assertEqual([e.request.requester for e in loaded.waitlist("CTC 102", DAY)], ["Ben"])
        # Owners survive the round trip.
        self.assertEqual(loaded.get("ES-0001").owner, "ana")
        self.assertEqual(loaded.get("ES-0002").owner, "")
        self.assertEqual(loaded.waitlist("CTC 102", DAY).peek().request.owner, "ben")

    def test_files_from_before_accounts_still_load(self):
        old = {"version": 1, "next_entry_id": 1, "waitlists": [], "reservations": [
            {"ref": "ES-0001", "room": "CTC 102", "date": DAY, "start": "09:00", "end": "10:00",
             "requester": "Ana", "participants": 20, "purpose": "Class", "status": "confirmed"}]}
        with open(os.path.join(self.folder, "reservations.json"), "w") as handle:
            json.dump(old, handle)
        loaded, warnings = storage.build_manager(self.folder)
        self.assertEqual(len(warnings), 0)
        self.assertEqual(loaded.get("ES-0001").owner, "")

    def test_broken_file_starts_empty_with_warning(self):
        with open(os.path.join(self.folder, "reservations.json"), "w") as handle:
            handle.write("{ not json")
        m, warnings = storage.build_manager(self.folder)
        self.assertEqual(len(m.records), 0)
        self.assertEqual(len(warnings), 1)
        self.assertTrue(os.path.exists(os.path.join(self.folder, "reservations.broken.json")))

    def test_saved_file_is_valid_json(self):
        m, _ = storage.build_manager(self.folder)
        storage.save_manager(m, self.folder)
        with open(os.path.join(self.folder, "reservations.json")) as handle:
            self.assertEqual(json.load(handle)["reservations"], [])


if __name__ == "__main__":
    unittest.main()
