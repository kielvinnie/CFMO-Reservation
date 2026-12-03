"""Tests for the ReservationManager: conflicts, rules, cancel and storage."""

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

    def test_conflict_check_matches_checking_every_record(self):
        """The hash table + linear search over k bookings must find a clash
        exactly when a search over all n records does."""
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
            everywhere = [r for r in m.records if r.is_active and r.room == "CTC 102" and r.date == DAY
                          and r.start < end and start < r.end]
            self.assertEqual(check.conflict is not None, len(everywhere) > 0)
            self.assertLessEqual(check.linear_comparisons, check.day_size)

    def test_each_day_stays_in_time_order(self):
        m = small_campus()
        for start, end in (("15:00", "16:00"), ("09:00", "10:00"), ("12:00", "13:00"), ("08:00", "09:00")):
            book(m, start=start, end=end)
        starts = [r.start for r in m.day_schedule("CTC 102", DAY)]
        self.assertEqual(starts, [to_minutes(t) for t in ("08:00", "09:00", "12:00", "15:00")])
        m.cancel("ES-0003")
        self.assertEqual(len(m.day_schedule("CTC 102", DAY)), 3)


class SuggestionTests(unittest.TestCase):
    def test_proposal_example_next_free_slot(self):
        # Room booked 1:30-2:30; a request for 2:00-3:00 should be offered 2:30-3:30.
        m = small_campus()
        book(m, start="13:30", end="14:30")
        book(m, start="16:00", end="17:00")
        result = m.book(request(start="14:00", end="15:00"), TODAY)
        self.assertEqual(result.next_free, (to_minutes("14:30"), to_minutes("15:30")))

    def test_suggested_slot_obeys_the_co_curricular_hour(self):
        # Tuesday, December 8: 4:00-5:00 PM is taken and a class asks for it.
        # 5:00-6:30 PM is the co-curricular hour, so the first slot a class can
        # use is 6:30-7:30 PM, and booking it must succeed.
        m = small_campus(enforce_lead_time=False)
        tuesday = "2026-12-08"
        book(m, date=tuesday, start="16:00", end="17:00")
        result = m.book(request(date=tuesday, start="16:00", end="17:00", purpose="Class"), TODAY)
        self.assertEqual(result.next_free, (to_minutes("18:30"), to_minutes("19:30")))
        start, end = result.next_free
        self.assertEqual(m.book(request(date=tuesday, start=hhmm(start), end=hhmm(end), purpose="Class"),
                                TODAY).status, "confirmed")
        # A meeting (not a class) may use 5:00 PM.
        result = m.book(request(date=tuesday, start="16:00", end="17:00"), TODAY)
        self.assertEqual(result.next_free, (to_minutes("17:00"), to_minutes("18:00")))

    def test_every_suggestion_can_actually_be_booked(self):
        rng = random.Random(8)
        purposes = ("Class", "Meeting / General Assembly")
        for _ in range(150):
            m = small_campus(enforce_lead_time=False)
            for _ in range(rng.randint(3, 12)):
                start = rng.randrange(450, 1200, 30)
                m.book(request(date="2026-12-08", start=hhmm(start), end=hhmm(start + rng.choice((30, 60, 90))),
                               room=rng.choice(("CTC 102", "CTC 103"))), TODAY)
            start = rng.randrange(450, 1200, 30)
            wanted = request(date="2026-12-08", start=hhmm(start), end=hhmm(start + 60), room="CTC 102",
                             participants=rng.choice((10, 30, 70)), purpose=rng.choice(purposes))
            result = m.book(wanted, TODAY)
            if result.status != "conflict":
                continue
            offers = []
            if result.next_free:
                offers.append(("CTC 102", result.next_free))
            offers += [(s.room.code, (wanted.start, wanted.end)) for s in result.alternatives]
            for room, (s, e) in offers:
                try_it = request(date="2026-12-08", start=hhmm(s), end=hhmm(e), room=room,
                                 participants=wanted.participants, purpose=wanted.purpose)
                with self.subTest(room=room, start=hhmm(s)):
                    self.assertEqual(m.book(try_it, TODAY).status, "confirmed")
                m.cancel(m.records[len(m.records) - 1].ref)       # undo, so the next offer is tested alone

    def test_alternatives_are_fewest_hops_first_and_fit_the_group(self):
        m = small_campus()
        book(m, start="13:30", end="14:30", participants=40)
        result = m.book(request(start="13:30", end="14:30", participants=40), TODAY)
        codes = [s.room.code for s in result.alternatives]
        self.assertEqual(codes[0], "CTC 103")           # same building, 0 hops
        self.assertNotIn("SOM 104", codes)              # only holds 22
        self.assertNotIn("SOM 111", codes)              # special hall: 40 < two-thirds of 98
        hops = [s.hops for s in result.alternatives]
        self.assertTrue(all(hops[i] <= hops[i + 1] for i in range(len(hops) - 1)))   # fewest hops first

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

    def test_no_bookings_on_sundays_or_holidays(self):
        self.assertEqual(self.fields_with_errors(date="2026-11-29"), {"date"})          # Sunday
        self.assertEqual(self.fields_with_errors(date="2026-11-30"), {"date"})          # Bonifacio Day
        self.assertEqual(self.m.book(request(date="2026-11-28"), TODAY).status, "confirmed")   # Saturday is fine
        relaxed = small_campus(enforce_lead_time=False)                                # even with the lead time off
        self.assertEqual(relaxed.book(request(date="2026-11-29"), TODAY).status, "invalid")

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


class CancelTests(unittest.TestCase):
    def setUp(self):
        self.m = small_campus()
        self.first = book(self.m, start="13:30", end="14:30")

    def test_cancel_frees_the_slot(self):
        record = self.m.cancel(self.first.ref)
        self.assertIs(record, self.first)
        self.assertEqual(record.status, CANCELLED)
        self.assertEqual(len(self.m.records), 1)          # kept in the array, so refs never shift
        self.assertEqual(book(self.m, start="13:30", end="14:30").status, CONFIRMED)

    def test_cannot_cancel_twice(self):
        from core.manager import ReservationError
        self.m.cancel(self.first.ref)
        with self.assertRaises(ReservationError):
            self.m.cancel(self.first.ref)

    def test_reference_numbers(self):
        for text in ("ES-0001", "es1", "ES1", "1", " ES-0001 "):
            self.assertIs(self.m.get(text), self.first, text)
        for text in ("-1", "ES--1", "0", "ES-0000", "ES-9999", "abc", "1.5", ""):
            self.assertIsNone(self.m.get(text), text)


class SearchAndSortTests(unittest.TestCase):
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

    def test_upcoming_is_in_time_order_and_skips_past_and_cancelled(self):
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
        m.book(BookingRequest("SOM 210", DAY, "09:00", "10:00", "Cara", 20, "Class", "CSCI 22 class"), TODAY)
        m.cancel("ES-0002")
        storage.save_manager(m, self.folder)

        loaded, warnings = storage.build_manager(self.folder)
        self.assertEqual(len(warnings), 0)
        self.assertEqual([r.ref for r in loaded.records], ["ES-0001", "ES-0002"])
        self.assertEqual(loaded.get("ES-0002").status, CANCELLED)
        self.assertIsNotNone(loaded.check_conflict("CTC 102", DAY, 840, 900).conflict)
        # Owners survive the round trip.
        self.assertEqual(loaded.get("ES-0001").owner, "ana")
        self.assertEqual(loaded.get("ES-0002").owner, "")

    def test_campus_map_buildings(self):
        m, _ = storage.build_manager(self.folder)
        self.assertEqual(m.building("CTC").name, "PLDT-CTC Building")
        self.assertEqual(m.building("Unknown").name, "Unknown")          # falls back to the code
        for code in m.buildings():                                        # every building has a place
            self.assertIsNotNone(m.places.get(code), code)

    def test_every_building_is_reachable_by_bfs(self):
        """With the real data, BFS from any building reaches every other one,
        so the search for other free rooms can always look across the whole campus."""
        m, _ = storage.build_manager(self.folder)
        total = m.campus.vertex_count
        for code in m.buildings():
            with self.subTest(start=code):
                self.assertEqual(len(m.campus.bfs(code)), total)

    def test_older_files_still_load(self):
        # Version 1 files had no owners and could hold waitlists; both are handled.
        old = {"version": 1, "next_entry_id": 1, "waitlists": [], "reservations": [
            {"ref": "ES-0001", "room": "CTC 102", "date": DAY, "start": "09:00", "end": "10:00",
             "requester": "Ana", "participants": 20, "purpose": "Class", "status": "confirmed",
             "from_waitlist": True}]}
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

    def test_wrongly_shaped_file_starts_empty_with_warning(self):
        with open(os.path.join(self.folder, "reservations.json"), "w") as handle:
            json.dump({"reservations": 5}, handle)
        m, warnings = storage.build_manager(self.folder)
        self.assertEqual(len(m.records), 0)
        self.assertEqual(len(warnings), 1)

    def test_impossible_bookings_in_the_file_are_skipped(self):
        good = {"room": "CTC 102", "date": DAY, "start": "09:00", "end": "10:00", "requester": "Ana",
                "participants": 20, "purpose": "Class", "status": "confirmed"}
        state = {"reservations": [good, dict(good, start="25:00"), dict(good, start="11:00", end="10:00"),
                                  dict(good, start="12:00", end="13:00", status="maybe")]}
        with open(os.path.join(self.folder, "reservations.json"), "w") as handle:
            json.dump(state, handle)
        m, warnings = storage.build_manager(self.folder)
        self.assertEqual(len(m.records), 1)
        self.assertEqual(len(warnings), 3)

    def test_saved_file_is_valid_json(self):
        m, _ = storage.build_manager(self.folder)
        storage.save_manager(m, self.folder)
        with open(os.path.join(self.folder, "reservations.json")) as handle:
            self.assertEqual(json.load(handle)["reservations"], [])


if __name__ == "__main__":
    unittest.main()
