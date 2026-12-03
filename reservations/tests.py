"""
Tests for the EagleSpace screens, using Django's test client.

Each test runs against a temporary copy of the data folder with sample
bookings, and "today" is frozen so the results never depend on the calendar.
The test database starts with the two demo accounts from
migrations/0001_demo_accounts.py: admin1 (admin) and andrew (student).
"""

import datetime
import json
import os
import re
import shutil
import tempfile
from html import unescape
from urllib.parse import urlencode, urljoin, urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.utils import OperationalError
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from . import demo_data, services
from .middleware import SetupCheckMiddleware

TODAY = datetime.date(2026, 11, 18)          # Wednesday
DEMO_DAY = "2026-11-23"                       # first bookable working day


class EagleSpaceTestCase(TestCase):
    """A temporary data folder with the demo bookings, and helpers to sign in."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        for name in ("rooms.json", "buildings.json", "holidays.json"):
            shutil.copy(os.path.join(settings.BASE_DIR, "data", name), self.folder)
        demo_data.write_demo(self.folder, TODAY)
        self.override = override_settings(EAGLESPACE_DATA_DIR=self.folder, EAGLESPACE_TODAY=TODAY.isoformat())
        self.override.enable()
        services.reset()
        with services.manager() as m:
            # Maria Santos's 1:30-2:30 PM booking in CTC 102 on the demo day.
            self.clash = next(b for b in m.day_schedule("CTC 102", DEMO_DAY) if b.start == 13 * 60 + 30)
            self.andrews = m.search(owner="andrew", status="confirmed")
        users = get_user_model().objects
        self.admin = users.get(username="admin1")
        self.student = users.get(username="andrew")

    def tearDown(self):
        self.override.disable()
        services.reset()
        shutil.rmtree(self.folder)

    def as_admin(self):
        self.client.force_login(self.admin)

    def as_student(self):
        self.client.force_login(self.student)

    def booking(self, **changes):
        data = {"room": "CTC 102", "date": DEMO_DAY, "start": "14:00", "end": "15:00",
                "requester": "Kiel Bejasa", "organization": "MSYS 30 class", "participants": "40",
                "purpose": "Meeting / General Assembly", "title": "Project meeting"}
        data.update(changes)
        return data

    def saved(self):
        with open(os.path.join(self.folder, "reservations.json"), encoding="utf-8") as handle:
            return json.load(handle)["reservations"]


# ---------------------------------------------------------------------------
# Signing in and out
# ---------------------------------------------------------------------------
class SignInTests(EagleSpaceTestCase):
    def test_every_page_needs_a_sign_in(self):
        for name, kwargs in (("dashboard", {}), ("rooms", {}), ("book", {}), ("search", {}),
                             ("reservation_detail", {"ref": self.clash.ref}), ("accounts", {}),
                             ("under_the_hood", {})):
            with self.subTest(page=name):
                url = reverse(name, kwargs=kwargs)
                response = self.client.get(url)
                self.assertRedirects(response, reverse("login") + "?next=" + url, fetch_redirect_response=False)

    def test_sign_in_page_shows_the_demo_accounts(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, "Sign in")
        self.assertContains(response, 'data-fill-username="admin1"')
        self.assertContains(response, 'data-fill-username="andrew"')
        with self.settings(EAGLESPACE_SHOW_DEMO_ACCOUNTS=False):
            self.assertNotContains(self.client.get(reverse("login")), "data-fill-username")

    def test_demo_accounts_sign_in_with_password_1(self):
        response = self.client.post(reverse("login"), {"username": "admin1", "password": "1"}, follow=True)
        self.assertContains(response, "Welcome, CFMO Admin!")
        self.assertContains(response, "signed in as an admin.")
        self.assertContains(response, "Today's schedule")          # the admin dashboard
        self.client.post(reverse("logout"))

        response = self.client.post(reverse("login"), {"username": "andrew", "password": "1"}, follow=True)
        self.assertContains(response, "Welcome, Andrew Zapico!")
        self.assertContains(response, "signed in as a student.")
        self.assertContains(response, "Hi, Andrew!")

    def test_wrong_password_is_refused(self):
        response = self.client.post(reverse("login"), {"username": "andrew", "password": "2"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Wrong username or password")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_sign_out_needs_post_and_signs_out(self):
        self.as_student()
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        response = self.client.post(reverse("logout"), follow=True)
        self.assertContains(response, "signed out.")
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_missing_tables_show_the_setup_page(self):
        request = RequestFactory().get("/")
        middleware = SetupCheckMiddleware(lambda r: None)
        response = middleware.process_exception(request, OperationalError("no such table: auth_user"))
        self.assertEqual(response.status_code, 503)
        self.assertIn("python manage.py migrate", response.content.decode())
        self.assertIsNone(middleware.process_exception(request, ValueError("something else")))


# ---------------------------------------------------------------------------
# Admin screens
# ---------------------------------------------------------------------------
class AdminScreenTests(EagleSpaceTestCase):
    def setUp(self):
        super().setUp()
        self.as_admin()

    def test_every_screen_loads(self):
        urls = [
            reverse("dashboard"),
            reverse("rooms"),
            reverse("rooms") + "?q=CTC%20102&building=CTC&min=40",
            reverse("room_schedule", kwargs={"code": "CTC 102"}) + f"?date={DEMO_DAY}",
            reverse("room_schedule", kwargs={"code": "CTC 102"}) + f"?date={DEMO_DAY}&duration=60&after=14:00",
            reverse("book"),
            reverse("search"),
            reverse("search") + "?sort=participants&status=confirmed",
            reverse("reservation_detail", kwargs={"ref": self.clash.ref}),
            reverse("accounts"),
            reverse("under_the_hood"),
            reverse("campus_map") + "?building=SOM&from=Sec+A&to=Gonzaga",
            reverse("help"),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_sees_names_and_owners(self):
        schedule = self.client.get(reverse("room_schedule", kwargs={"code": "CTC 102"}), {"date": DEMO_DAY})
        self.assertContains(schedule, "Maria Santos")
        self.assertNotContains(schedule, "Reserved</span>")
        detail = self.client.get(reverse("reservation_detail", kwargs={"ref": self.clash.ref}))
        self.assertContains(detail, "maria.santos")          # "Booked from account"

    def test_unknown_room_and_reference_show_not_found(self):
        self.assertEqual(self.client.get(reverse("room_schedule", kwargs={"code": "XYZ 1"})).status_code, 404)
        self.assertEqual(self.client.get(reverse("reservation_detail", kwargs={"ref": "ES-9999"})).status_code, 404)

    def test_invalid_request_shows_errors_beside_fields(self):
        response = self.client.post(reverse("book"), self.booking(date="2026-11-19", participants="500"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "3 clear working days")
        self.assertContains(response, "CTC 102 holds 80 people")

    def test_organization_is_required(self):
        response = self.client.post(reverse("book"), self.booking(start="14:30", end="15:30", organization=""))
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], "organization", "This field is required.")
        self.assertNotContains(response, "Office, organization or class <span class=\"muted\"")   # no "(optional)"

    def test_conflict_offers_next_free_slot_and_alternatives(self):
        response = self.client.post(reverse("book"), self.booking())
        self.assertEqual(response.status_code, 409)
        self.assertContains(response, "already booked", status_code=409)
        self.assertContains(response, self.clash.ref, status_code=409)
        self.assertContains(response, "Same room, 2:30–3:30 PM", status_code=409)

    def test_admin_can_book_for_someone_else(self):
        response = self.client.post(reverse("book"), self.booking(start="14:30", end="15:30"))
        self.assertEqual(response.status_code, 302)
        saved = self.saved()[-1]
        self.assertEqual(saved["requester"], "Kiel Bejasa")
        self.assertEqual(saved["owner"], "admin1")
        self.assertContains(self.client.get(response.url), "Booked!")

    def test_a_booking_that_already_happened_cannot_be_cancelled(self):
        with override_settings(EAGLESPACE_TODAY="2026-11-24"):         # the day after the demo day
            detail = self.client.get(reverse("reservation_detail", kwargs={"ref": self.clash.ref}))
            self.assertNotContains(detail, "Cancel reservation")
            response = self.client.post(reverse("cancel", kwargs={"ref": self.clash.ref}), follow=True)
            self.assertContains(response, "already happened")
        self.assertEqual(self.saved()[self.clash.number - 1]["status"], "confirmed")

    def test_odd_addresses_never_crash(self):
        schedule = reverse("room_schedule", kwargs={"code": "CTC 102"})
        for query in ({"date": "9999-12-31"}, {"date": "0001-01-01"}, {"date": "nope"},
                      {"duration": "abc", "after": "25:00"}, {"duration": "-30", "after": "07:45"}):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(schedule, query).status_code, 200)
        # A start time between half hours is rounded up, so the slot offered can be booked.
        page = self.client.get(schedule, {"date": DEMO_DAY, "duration": "30", "after": "07:45"})
        self.assertEqual(page.context["finder"]["slot"][0] % 30, 0)
        for ref in ("-1", "ES-9999", "abc"):
            with self.subTest(ref=ref):
                self.assertEqual(self.client.get(reverse("reservation_detail", kwargs={"ref": ref})).status_code, 404)

    def test_sunday_schedule_has_nothing_to_book(self):
        sunday = reverse("room_schedule", kwargs={"code": "CTC 102"})
        page = self.client.get(sunday, {"date": "2026-11-29", "duration": "60"})
        self.assertContains(page, "This day is Sunday")
        self.assertNotContains(page, "slot--free")
        self.assertIsNone(page.context["finder"]["slot"])
        response = self.client.post(reverse("book"), self.booking(date="2026-11-29"))
        self.assertContains(response, "can&#x27;t be booked on Sundays")

    def test_cancel_twice_shows_an_error(self):
        url = reverse("cancel", kwargs={"ref": self.clash.ref})
        self.client.post(url)
        response = self.client.post(url, follow=True)
        self.assertContains(response, "already cancelled")

    def test_search_and_sort(self):
        response = self.client.get(reverse("search"), {"room": "CTC 102", "date": DEMO_DAY, "sort": "datetime"})
        self.assertContains(response, self.clash.ref)
        with services.manager() as m:
            self.assertEqual(m.metrics.sort[0], "Merge sort")
        self.client.get(reverse("search"), {"sort": "participants"})
        with services.manager() as m:
            self.assertEqual(m.metrics.sort[:2], ("Merge sort", "Participants"))
        response = self.client.get(reverse("search"), {"requester": "maria"})
        self.assertContains(response, "Maria Santos")
        response = self.client.get(reverse("search"), {"date": "not-a-date"})
        self.assertContains(response, "wasn")       # "That date wasn't valid..."


# ---------------------------------------------------------------------------
# Every link and button
# ---------------------------------------------------------------------------
class LinkCheckTests(EagleSpaceTestCase):
    """Follow every link and every search/filter form on every page, as both
    roles, and check that each one opens without an error."""

    def collect(self, html):
        """Internal links, and the addresses that GET forms would submit to."""
        targets = []
        for href in re.findall(r'<a [^>]*href="([^"#][^"]*)"', html):
            if not href.startswith(("http", "mailto:", "tel:")):
                targets.append(unescape(href))
        for action, body in re.findall(r'<form [^>]*method="get"[^>]*?(?:action="([^"]*)")?[^>]*>(.*?)</form>',
                                       html, re.S):
            fields = re.findall(r'<(?:input|select)[^>]*name="([^"]+)"[^>]*?(?:value="([^"]*)")?', body)
            targets.append((unescape(action) or "") + "?" + urlencode([(n, unescape(v)) for n, v in fields]))
        return targets

    def crawl(self):
        seen, queue, per_page = set(), ["/"], {}
        while queue:
            url = urljoin("http://testserver/", queue.pop(0))
            path = urlsplit(url).path
            kind = re.sub(r"/(reservations|rooms|accounts)/[^/]+/", r"/\1/X/", path)
            if url in seen or per_page.get(kind, 0) >= 15:     # a sample of each kind of page is enough
                continue
            seen.add(url)
            per_page[kind] = per_page.get(kind, 0) + 1
            response = self.client.get(url)
            with self.subTest(url=url):
                self.assertIn(response.status_code, (200, 302))
            if response.status_code == 200 and "text/html" in response["Content-Type"]:
                for target in self.collect(response.content.decode()):
                    queue.append(urljoin(url, target))
        return per_page

    def test_every_link_works_for_an_admin(self):
        self.as_admin()
        pages = self.crawl()
        self.assertIn("/under-the-hood/", pages)
        self.assertIn("/accounts/", pages)

    def test_every_link_works_for_a_student(self):
        self.as_student()
        pages = self.crawl()
        self.assertIn("/map/", pages)
        self.assertNotIn("/accounts/", pages)


# ---------------------------------------------------------------------------
# Student screens
# ---------------------------------------------------------------------------
class StudentScreenTests(EagleSpaceTestCase):
    def setUp(self):
        super().setUp()
        self.as_student()

    def test_student_screens_load(self):
        urls = [
            reverse("dashboard"),
            reverse("rooms"),
            reverse("room_schedule", kwargs={"code": "CTC 102"}) + f"?date={DEMO_DAY}",
            reverse("book"),
            reverse("search"),
            reverse("reservation_detail", kwargs={"ref": self.andrews[0].ref}),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_pages_are_off_limits(self):
        for url in (reverse("accounts"), reverse("under_the_hood")):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), "Admins only", status_code=403)
        self.assertEqual(self.client.post(reverse("delete_account", kwargs={"username": "admin1"})).status_code, 403)
        self.assertTrue(get_user_model().objects.filter(username="admin1").exists())

    def test_nav_shows_student_links_only(self):
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "My reservations")
        self.assertNotContains(page, reverse("under_the_hood"))
        self.assertNotContains(page, reverse("accounts"))
        self.assertContains(page, reverse("campus_map"))
        self.assertContains(page, reverse("help"))

    def test_other_peoples_reservations_are_private(self):
        detail = reverse("reservation_detail", kwargs={"ref": self.clash.ref})
        self.assertContains(self.client.get(detail), "booked from another account", status_code=403)
        cancel = self.client.post(reverse("cancel", kwargs={"ref": self.clash.ref}))
        self.assertEqual(cancel.status_code, 403)
        with services.manager() as m:
            self.assertTrue(m.get(self.clash.ref).is_active)        # still booked

    def test_schedule_hides_names_but_shows_the_time(self):
        page = self.client.get(reverse("room_schedule", kwargs={"code": "CTC 102"}), {"date": DEMO_DAY})
        self.assertContains(page, "Reserved")
        self.assertContains(page, "1:30–2:30 PM")
        self.assertNotContains(page, "Maria Santos")
        self.assertNotContains(page, reverse("reservation_detail", kwargs={"ref": self.clash.ref}))

    def test_my_reservations_lists_only_mine(self):
        page = self.client.get(reverse("search"))
        self.assertContains(page, "My reservations")
        for record in self.andrews:
            self.assertContains(page, record.ref)
        self.assertNotContains(page, self.clash.ref)
        self.assertNotContains(page, 'name="requester"')          # no requester filter for students

    def test_booking_uses_my_name_and_account(self):
        response = self.client.post(reverse("book"),
                                    self.booking(start="14:30", end="15:30", requester="Someone Else"))
        self.assertEqual(response.status_code, 302)
        saved = self.saved()[-1]
        self.assertEqual(saved["requester"], "Andrew Zapico")       # the locked field ignores what was sent
        self.assertEqual(saved["owner"], "andrew")
        self.assertContains(self.client.get(response.url), "Booked!")

    def test_conflict_page_hides_who_booked_it(self):
        response = self.client.post(reverse("book"), self.booking())
        self.assertContains(response, "another reservation (1:30–2:30 PM)", status_code=409)
        self.assertNotContains(response, "Maria Santos", status_code=409)

    def test_cancel_my_own_booking(self):
        mine = self.andrews[len(self.andrews) - 1]          # his latest booking (the array has no negative indexes)
        response = self.client.post(reverse("cancel", kwargs={"ref": mine.ref}), follow=True)
        self.assertContains(response, f"Cancelled {mine.ref}")
        with services.manager() as m:
            self.assertFalse(m.get(mine.ref).is_active)


# ---------------------------------------------------------------------------
# The clash story across both roles
# ---------------------------------------------------------------------------
class ClashStoryTests(EagleSpaceTestCase):
    def test_clash_then_admin_cancels_then_student_books(self):
        # andrew asks for 2:00-3:00 PM, which clashes with the 1:30-2:30 booking.
        self.as_student()
        self.assertEqual(self.client.post(reverse("book"), self.booking()).status_code, 409)

        # The admin cancels the 1:30-2:30 booking; nobody is booked automatically.
        self.as_admin()
        response = self.client.post(reverse("cancel", kwargs={"ref": self.clash.ref}), follow=True)
        self.assertContains(response, f"Cancelled {self.clash.ref}")
        with services.manager() as m:
            self.assertFalse(m.get(self.clash.ref).is_active)
            records_before = len(m.records)

        # Now andrew's 2:00-3:00 request goes through.
        self.as_student()
        response = self.client.post(reverse("book"), self.booking())
        self.assertEqual(response.status_code, 302)
        with services.manager() as m:
            self.assertEqual(len(m.records), records_before + 1)
        self.assertContains(self.client.get(reverse("dashboard")), "2:00–3:00 PM")



# ---------------------------------------------------------------------------
# Campus map and help (both roles)
# ---------------------------------------------------------------------------
class MapAndHelpTests(EagleSpaceTestCase):
    def test_map_loads_for_both_roles(self):
        for sign_in in (self.as_admin, self.as_student):
            sign_in()
            page = self.client.get(reverse("campus_map"))
            self.assertContains(page, "Campus map")
            self.assertContains(page, "https://maps.google.com/maps?ll=")   # whole campus
            self.assertContains(page, "https://www.admuorsem.com/map")

    def test_picking_a_building_lists_its_rooms(self):
        self.as_student()
        page = self.client.get(reverse("campus_map"), {"building": "CTC"})
        self.assertContains(page, "PLDT-CTC Building")
        self.assertContains(page, reverse("room_schedule", kwargs={"code": "CTC 102"}))
        self.assertContains(page, "maps.google.com/maps?q=14.638263,121.07672&amp;z=18")   # a pin on CTC
        page = self.client.get(reverse("campus_map"), {"building": "Nowhere"})
        self.assertContains(page, "Pick a building.")

    def test_walking_directions_between_two_buildings(self):
        self.as_student()
        page = self.client.get(reverse("campus_map"), {"from": "CTC", "to": "Faber Hall"})
        self.assertEqual(page.context["trip"][0].code, "CTC")
        self.assertEqual(page.context["trip"][1].code, "Faber Hall")
        self.assertContains(page, "travelmode=walking")
        page = self.client.get(reverse("campus_map"), {"from": "CTC", "to": "CTC"})
        self.assertContains(page, "already there")
        page = self.client.get(reverse("campus_map"), {"from": "CTC", "to": "Nowhere"})
        self.assertIsNone(page.context["trip"])

    def test_help_page_has_cfmo_contacts(self):
        self.as_student()
        page = self.client.get(reverse("help"))
        self.assertContains(page, "lsreservations.fmo@ateneo.edu")
        self.assertContains(page, "local 4268")
        self.assertContains(page, "Monday, November 23")              # earliest bookable day


# ---------------------------------------------------------------------------
# Accounts page
# ---------------------------------------------------------------------------
class AccountTests(EagleSpaceTestCase):
    def setUp(self):
        super().setUp()
        self.as_admin()

    def new_account(self, **changes):
        data = {"username": "kiel", "first_name": "Kiel", "last_name": "Bejasa", "role": "student",
                "password1": "1", "password2": "1"}
        data.update(changes)
        return self.client.post(reverse("accounts"), data, follow=True)

    def test_accounts_page_lists_both_demo_accounts_with_booking_counts(self):
        page = self.client.get(reverse("accounts"))
        self.assertContains(page, "admin1")
        self.assertContains(page, "andrew")
        self.assertEqual(page.context["rows"][1]["confirmed"], len(self.andrews))

    def test_admin_creates_an_account_that_can_sign_in(self):
        response = self.new_account()
        self.assertContains(response, "Created the student account “kiel”")
        user = get_user_model().objects.get(username="kiel")
        self.assertFalse(user.is_staff)
        self.assertNotEqual(user.password, "1")                     # stored as a hash
        self.client.post(reverse("logout"))
        response = self.client.post(reverse("login"), {"username": "kiel", "password": "1"}, follow=True)
        self.assertContains(response, "Hi, Kiel!")

    def test_new_admin_account(self):
        self.new_account(username="cfmo2", role="admin")
        self.assertTrue(get_user_model().objects.get(username="cfmo2").is_staff)

    def test_account_form_errors(self):
        response = self.new_account(username="Andrew")                   # taken (any capitalisation)
        self.assertContains(response, "already taken")
        response = self.new_account(password2="2")
        self.assertContains(response, "don&#x27;t match")
        response = self.new_account(username="bad name!")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username="bad name!").exists())

    def test_delete_an_account_but_not_yourself(self):
        response = self.client.post(reverse("delete_account", kwargs={"username": "admin1"}), follow=True)
        self.assertContains(response, "You can&#x27;t delete the account you&#x27;re signed in with.")
        response = self.client.post(reverse("delete_account", kwargs={"username": "andrew"}), follow=True)
        self.assertContains(response, "Deleted the account “andrew”")
        self.assertFalse(get_user_model().objects.filter(username="andrew").exists())
        with services.manager() as m:                                   # bookings stay
            self.assertEqual(len(m.search(owner="andrew", status="confirmed")), len(self.andrews))
