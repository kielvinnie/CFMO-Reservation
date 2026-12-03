"""
EagleSpace screens.

Views stay thin on purpose: they read the form or the query string, ask the
ReservationManager (core/manager.py) to do the work, save when something
changed, and render a template. No searching or sorting of reservations
happens here, and reservations never touch the database.

The database holds only the login accounts (Django's built-in auth app).
Who may do what is decided in permissions.py: admins see and manage
everything; students book rooms and manage their own reservations.
"""

import datetime
from urllib.parse import urlencode as query_string

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.http import HttpResponseServerError
from django.shortcuts import redirect, render
from django.template import loader
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_POST

from core.counter import OpCounter
from core.dynamic_array import DynamicArray
from core.manager import SORT_ORDERS, ReservationError
from core.models import CANCELLED, CONFIRMED
from core.searching import linear_search
from core.sorting import merge_sort
from core.timeutil import CLOSING, OPENING, SLOT, clock, hhmm, nice_date, parse_date, to_minutes
from core.validation import closed_reason, earliest_bookable_date

from . import services
from .forms import AccountForm, ReservationForm
from .permissions import admin_required, can_see, display_name, forbidden, is_admin

DURATIONS = ((30, "30 min"), (60, "1 hour"), (90, "1.5 hours"), (120, "2 hours"), (180, "3 hours"), (240, "4 hours"))


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _not_found(request, title, message):
    return render(request, "reservations/not_found.html", {"title": title, "message": message}, status=404)


def _not_yours(request, record):
    return forbidden(request, "That's someone else's reservation",
                     f"{record.ref} was booked from another account, so only its owner and the CFMO admins "
                     "can open or cancel it.")


def _parse_day(text, fallback):
    """A date from the address bar, or ``fallback`` if it's missing, invalid or absurd.

    Years outside 2000-2100 are refused so "previous day" / "next day" can
    never step past the calendar's limits (year 1 or 9999).
    """
    try:
        day = parse_date(text) if text else fallback
    except ValueError:
        return fallback
    return day if 2000 <= day.year <= 2100 else fallback


def _int(text, default=0):
    try:
        return int(text)
    except (TypeError, ValueError):
        return default


def _book_url(**fields):
    """Link to the booking form with some fields filled in."""
    clean = {k: v for k, v in fields.items() if v not in (None, "")}
    return reverse("book") + ("?" + urlencode(clean) if clean else "")


def _hidden_fields(request_obj, **overrides):
    """(name, value) pairs that re-submit a booking request, with some fields replaced."""
    data = request_obj.form_data()
    data.update(overrides)
    return list(data.items())


def _has_ended(record):
    """True once a booking's end time has passed (it can't be cancelled then)."""
    today = services.today().isoformat()
    return record.date < today or (record.date == today and record.end <= services.now_minutes())


def _locked_requester(user):
    """Students always book under their own name; admins may type anyone's."""
    return None if is_admin(user) else display_name(user)


# ---------------------------------------------------------------------------
# 0. Signing in and out
# ---------------------------------------------------------------------------
class SignInView(LoginView):
    """Django's login view (it checks the hashed password) with EagleSpace's page."""

    template_name = "reservations/login.html"
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["show_demo_accounts"] = getattr(settings, "EAGLESPACE_SHOW_DEMO_ACCOUNTS", False)
        return context

    def form_valid(self, form):
        user = form.get_user()
        role = "an admin" if user.is_staff else "a student"
        messages.success(self.request, f"Welcome, {display_name(user)}! You're signed in as {role}.")
        return super().form_valid(form)


@require_POST
def sign_out(request):
    logout(request)
    messages.info(request, "You've signed out.")
    return redirect("login")


# ---------------------------------------------------------------------------
# 1. Dashboard (one for admins, one for students)
# ---------------------------------------------------------------------------
@login_required
def dashboard(request):
    if is_admin(request.user):
        return _admin_dashboard(request)
    return _student_dashboard(request)


def _admin_dashboard(request):
    today = services.today()
    today_iso = today.isoformat()
    with services.manager() as m:
        todays = m.bookings_on(today_iso)                      # linear search + merge sort
        upcoming = m.upcoming(today_iso, services.now_minutes(), 5)   # linear search + merge sort
        confirmed, cancelled = m.counts()
        context = {
            "todays": todays,
            "upcoming": upcoming,
            "confirmed": confirmed,
            "cancelled": cancelled,
            "room_count": len(m.rooms),
            "building_count": m.campus.vertex_count,
            "earliest": earliest_bookable_date(today, m.holidays),
        }
    return render(request, "reservations/dashboard.html", context)


def _student_dashboard(request):
    today = services.today()
    username = request.user.username
    with services.manager() as m:
        upcoming = m.upcoming(today.isoformat(), services.now_minutes(), 5, owner=username)   # linear search + merge sort
        confirmed, cancelled = m.counts(owner=username)
        context = {
            "upcoming": upcoming,
            "upcoming_total": m.metrics.upcoming[0],
            "confirmed": confirmed,
            "cancelled": cancelled,
            "room_count": len(m.rooms),
            "building_count": m.campus.vertex_count,
            "earliest": earliest_bookable_date(today, m.holidays),
        }
    return render(request, "reservations/dashboard_student.html", context)


# ---------------------------------------------------------------------------
# 2. Room directory
# ---------------------------------------------------------------------------
@login_required
def room_directory(request):
    building = request.GET.get("building", "")
    min_capacity = max(0, _int(request.GET.get("min"), 0))
    query = request.GET.get("q", "").strip()
    with services.manager() as m:
        exact = m.find_room(query) if query else None          # hash table lookup
        lookup = m.metrics.room_lookup if query else None
        rooms = m.filter_rooms(building, min_capacity)         # linear search over the A-Z list
        if query:
            needle = query.casefold()
            rooms = linear_search(rooms, lambda r: needle in r.code.casefold() or needle in r.name.casefold())
        largest = 1
        for room in rooms:
            if room.capacity > largest:
                largest = room.capacity
        context = {
            "rooms": rooms,
            "buildings": m.buildings(),
            "building": building,
            "min_capacity": min_capacity or "",
            "query": query,
            "exact": exact,
            "lookup": lookup,
            "total": len(m.rooms),
            "scale": min(largest, 300),
        }
    return render(request, "reservations/rooms.html", context)


# ---------------------------------------------------------------------------
# 3. Room schedule (one room, one day)
# ---------------------------------------------------------------------------
@login_required
def room_schedule(request, code):
    today = services.today()
    with services.manager() as m:
        room = m.find_room(code)
        if room is None:
            return _not_found(request, "Room not found", f"There is no room called “{code}” in the directory.")
        day = _parse_day(request.GET.get("date"), today)
        day_iso = day.isoformat()
        bookings = m.day_schedule(room.code, day_iso)          # hash table lookup
        closed = closed_reason(day, m.holidays)                # "Sunday", "a holiday" or ""
        gaps = DynamicArray() if closed else m.free_gaps(room.code, day_iso)

        # "Find the next free slot" walks the sorted day from the front.
        finder = None
        if "duration" in request.GET:
            duration = min(max(_int(request.GET.get("duration"), 60), SLOT), CLOSING - OPENING)
            try:
                after = to_minutes(request.GET.get("after") or "07:30")
            except ValueError:
                after = OPENING
            after = -(-after // SLOT) * SLOT          # round up to a half hour, so the slot found is bookable
            counter = OpCounter()
            slot = None if closed else m.next_free_slot(room.code, day_iso, duration, after, counter)
            finder = {"duration": duration, "after": after, "slot": slot, "comparisons": counter.count,
                      "k": len(bookings),
                      "book_url": _book_url(room=room.code, date=day_iso, start=hhmm(slot[0]),
                                            end=hhmm(slot[1])) if slot else ""}

    # Timeline rows: one row per 30 minutes from 7:30 AM to 9:00 PM.
    def row(minute):
        return (minute - OPENING) // SLOT + 1

    blocks = []
    for booking in bookings:
        blocks.append({"kind": "booked", "item": booking, "row_start": row(booking.start),
                       "row_end": row(booking.end), "short": booking.end - booking.start <= SLOT,
                       "visible": can_see(request.user, booking),
                       "mine": booking.owner == request.user.username})
    for start, end in gaps:
        blocks.append({"kind": "free", "start": start, "end": end, "row_start": row(start), "row_end": row(end),
                       "short": end - start <= SLOT,
                       "book_url": _book_url(room=room.code, date=day_iso, start=hhmm(start),
                                             end=hhmm(min(end, start + 60)))})
    labels = [{"row": row(minute), "text": clock(minute) if minute % 60 == 0 else "",
               "hour": minute % 60 == 0} for minute in range(OPENING, CLOSING, SLOT)]

    one_day = datetime.timedelta(days=1)
    context = {
        "room": room,
        "day": day,
        "day_iso": day_iso,
        "prev_day": (day - one_day).isoformat(),
        "next_day": (day + one_day).isoformat(),
        "is_today": day == today,
        "closed": closed,
        "bookings": bookings,
        "gaps": gaps,
        "blocks": blocks,
        "labels": labels,
        "finder": finder,
        "durations": DURATIONS,
        "after_options": [(hhmm(t), clock(t)) for t in range(OPENING, CLOSING, SLOT)],
        "book_url": _book_url(room=room.code, date="" if closed else day_iso),
    }
    return render(request, "reservations/room_schedule.html", context)


# ---------------------------------------------------------------------------
# 4 + 5. New reservation and its result
# ---------------------------------------------------------------------------
@login_required
def book(request):
    today = services.today()
    with services.manager() as m:
        rooms, buildings = m.all_rooms(), m.buildings()
        earliest = earliest_bookable_date(today, m.holidays)
    requester = _locked_requester(request.user)

    if request.method == "POST":
        form = ReservationForm(request.POST, rooms=rooms, buildings=buildings, requester=requester)
        if form.is_valid():
            with services.manager() as m:
                result = m.book(form.to_request(owner=request.user.username), today)
                if result.ok:
                    services.save()
                    record = result.reservation
                    messages.success(request, f"Booked! {record.ref}: {record.room} on "
                                              f"{nice_date(record.date)}, {record.time_range}.")
                    return redirect("reservation_detail", ref=record.ref)
                if result.status == "conflict":
                    return _render_conflict(request, m, result)
            form.apply_violations(result.errors)
    else:
        initial = {"date": earliest.isoformat(), "start": "13:00", "end": "14:00"}
        for name in ("room", "date", "start", "end", "requester", "organization", "participants", "purpose", "title"):
            if request.GET.get(name):
                initial[name] = request.GET[name]
        form = ReservationForm(initial=initial, rooms=rooms, buildings=buildings, requester=requester)

    return render(request, "reservations/book.html", {"form": form, "earliest": earliest})


def _render_conflict(request, m, result):
    """Screen 5 (conflict): the clash, the next free slot in the same room, and other free rooms."""
    req = result.request
    clash = result.conflict
    room = m.find_room(req.room, record=False)
    alternatives = []
    for suggestion in result.alternatives:
        alternatives.append({"room": suggestion.room, "hops": suggestion.hops,
                             "fields": _hidden_fields(req, room=suggestion.room.code)})
    same_day = []
    for booking in m.day_schedule(req.room, req.date):
        same_day.append({"b": booking, "visible": can_see(request.user, booking), "clash": booking is clash})
    context = {
        "result": result,
        "req": req,
        "room": room,
        "clash": clash,
        "clash_visible": can_see(request.user, clash),
        "same_day": same_day,
        "next_free_fields": _hidden_fields(req, start=hhmm(result.next_free[0]), end=hhmm(result.next_free[1]))
        if result.next_free else None,
        "alternatives": alternatives,
        "edit_url": _book_url(**req.form_data()),
    }
    return render(request, "reservations/booking_conflict.html", context, status=409)


# ---------------------------------------------------------------------------
# 6. Search and sort (admins: everyone's; students: their own)
# ---------------------------------------------------------------------------
@login_required
def search(request):
    admin = is_admin(request.user)
    room = request.GET.get("room", "")
    requester = request.GET.get("requester", "").strip() if admin else ""
    status = request.GET.get("status", "")
    if status not in ("", CONFIRMED, CANCELLED):
        status = ""
    order = request.GET.get("sort", "datetime")
    if order not in ("datetime", "room", "participants"):
        order = "datetime"
    date = request.GET.get("date", "")
    if date:
        try:
            date = parse_date(date).isoformat()
        except ValueError:
            messages.warning(request, "That date wasn't valid, so it was ignored.")
            date = ""

    with services.manager() as m:
        results = m.search(room=room, date=date, requester=requester, status=status,     # linear search
                           owner=None if admin else request.user.username)
        ordered = m.sort(results, order)                                              # merge sort
        context = {
            "results": ordered,
            "rooms": m.all_rooms(),
            "room": room,
            "date": date,
            "requester": requester,
            "status": status,
            "order": order,
            "orders": SORT_ORDERS,
            "search_info": m.metrics.search,
            "sort_info": m.metrics.sort,
            "filtered": bool(room or date or requester or status),
        }
    return render(request, "reservations/search.html", context)


# ---------------------------------------------------------------------------
# 7. Reservation details and cancel
# ---------------------------------------------------------------------------
@login_required
def reservation_detail(request, ref):
    with services.manager() as m:
        record = m.get(ref)                    # O(1): ES-0007 is array index 6
        if record is None:
            return _not_found(request, "Reservation not found", f"There is no reservation called “{ref}”.")
        if not can_see(request.user, record):
            return _not_yours(request, record)
        room = m.find_room(record.room, record=False)
        same_day = m.day_schedule(record.room, record.date)
    try:
        created = datetime.datetime.fromisoformat(record.created_at) if record.created_at else None
    except ValueError:
        created = None
    return render(request, "reservations/reservation_detail.html", {
        "r": record, "room": room, "same_day": same_day, "ended": _has_ended(record),
        "day": parse_date(record.date), "created": created,
        "schedule_url": reverse("room_schedule", kwargs={"code": record.room}) + "?" + urlencode({"date": record.date}),
    })


@login_required
@require_POST
def cancel(request, ref):
    with services.manager() as m:
        record = m.get(ref)
        if record is None:
            messages.error(request, f"No reservation called {ref}.")
            return redirect("search")
        if not can_see(request.user, record):
            return _not_yours(request, record)
        if record.is_active and _has_ended(record):
            messages.error(request, f"{record.ref} has already happened, so it can't be cancelled.")
            return redirect("reservation_detail", ref=record.ref)
        try:
            record = m.cancel(ref)
        except ReservationError as error:
            messages.error(request, str(error))
            return redirect("reservation_detail", ref=record.ref)
        services.save()
    messages.success(request, f"Cancelled {record.ref}. The slot is free again.")
    return redirect("reservation_detail", ref=record.ref)


# ---------------------------------------------------------------------------
# 7b. Campus map (everyone)
# ---------------------------------------------------------------------------
ORSEM_MAP_URL = "https://www.admuorsem.com/map"
CAMPUS_CENTER = "14.6393,121.0776"            # middle of the Loyola Heights campus


def _map_embed_url(building=None):
    """Google Maps embed: a pin on ``building``, or the whole campus."""
    if building is not None and building.has_location:
        # The comma must stay a plain comma, or Google treats it as a search and drops no pin.
        return "https://maps.google.com/maps?" + query_string(
            {"q": building.location, "z": 18, "output": "embed"}, safe=",")
    return "https://maps.google.com/maps?" + query_string({"ll": CAMPUS_CENTER, "z": 17, "output": "embed"}, safe=",")


def _walking_url(origin, destination):
    """Google Maps walking directions between two buildings (opens in a new tab)."""
    return "https://www.google.com/maps/dir/?" + urlencode(
        {"api": 1, "origin": origin.location, "destination": destination.location, "travelmode": "walking"})


def _google_place_url(building):
    return "https://www.google.com/maps/search/?" + urlencode({"api": 1, "query": building.location})


@login_required
def campus_map(request):
    selected = request.GET.get("building", "")
    start = request.GET.get("from", "")
    goal = request.GET.get("to", "")
    with services.manager() as m:
        codes = merge_sort(m.buildings(), key=lambda code: m.building(code).name.casefold())  # A-Z by full name
        if selected and not m.campus.has_vertex(selected):
            selected = ""
        if not (m.campus.has_vertex(start) and m.campus.has_vertex(goal)):
            start = goal = ""
        trip = (m.building(start), m.building(goal)) if start else None

        buildings = []
        for code in codes:
            place = m.building(code)
            buildings.append({"code": code, "name": place.name, "selected": code == selected,
                              "rooms": len(m.rooms_by_building.get(code, ())),
                              "url": "?" + urlencode({"building": code, **({"from": start, "to": goal} if start else {})})})

        detail = None
        if selected:
            place = m.building(selected)
            detail = {"code": selected, "name": place.name, "rooms": m.filter_rooms(selected),
                      "neighbours": [m.building(n) for n in m.campus.neighbours(selected)],
                      "google_url": _google_place_url(place)}
        choices = [(code, m.building(code).name) for code in codes]

        # The map shows the selected building, else the destination, else the whole campus.
        if selected:
            focus = m.building(selected)
        elif trip:
            focus = trip[1]
        else:
            focus = None
        walking_url = _walking_url(trip[0], trip[1]) if trip and start != goal else ""

    return render(request, "reservations/campus_map.html", {
        "buildings": buildings, "detail": detail, "selected": selected,
        "start": start, "goal": goal, "trip": trip, "walking_url": walking_url, "choices": choices,
        "embed_url": _map_embed_url(focus), "focus": focus, "orsem_url": ORSEM_MAP_URL,
    })


# ---------------------------------------------------------------------------
# 7c. Help (everyone)
# ---------------------------------------------------------------------------
@login_required
def help_page(request):
    with services.manager() as m:
        earliest = earliest_bookable_date(services.today(), m.holidays)
    return render(request, "reservations/help.html", {"earliest": earliest})


# ---------------------------------------------------------------------------
# 8. Accounts (admins only)
# ---------------------------------------------------------------------------
@admin_required
def accounts(request):
    if request.method == "POST":
        form = AccountForm(request.POST)
        if form.is_valid():
            user = form.save()
            role = "admin" if user.is_staff else "student"
            messages.success(request, f"Created the {role} account “{user.username}”. "
                                      "They can sign in now.")
            return redirect("accounts")
    else:
        form = AccountForm()

    with services.manager() as m:
        tally = m.bookings_by_owner()          # one O(n) pass, then an O(1) lookup per account
    rows = []
    users = DynamicArray.from_iterable(get_user_model().objects.all())
    users = merge_sort(users, key=lambda u: (not u.is_staff, u.username.casefold()))   # admins first, then A-Z
    for user in users:
        counts = tally.get(user.username) or (0, 0)
        rows.append({"user": user, "name": display_name(user), "confirmed": counts[0], "cancelled": counts[1],
                     "is_self": user.pk == request.user.pk})
    return render(request, "reservations/accounts.html", {"form": form, "rows": rows})


@admin_required
@require_POST
def delete_account(request, username):
    if username == request.user.username:
        messages.error(request, "You can't delete the account you're signed in with.")
        return redirect("accounts")
    user = get_user_model().objects.filter(username=username).first()
    if user is None:
        messages.error(request, f"There is no account called “{username}”.")
        return redirect("accounts")
    user.delete()
    messages.success(request, f"Deleted the account “{username}”. Its reservations stay on the calendar.")
    return redirect("accounts")


# ---------------------------------------------------------------------------
# 9. Under the Hood (admins only)
# ---------------------------------------------------------------------------
@admin_required
def under_the_hood(request):
    today_iso = services.today().isoformat()
    with services.manager() as m:
        records = m.records
        array = {"size": len(records), "capacity": records.capacity, "resizes": records.resize_count,
                 "slots": [i < len(records) for i in range(records.capacity)]}

        lengths = m.day_index.bucket_lengths()
        longest = m.day_index.longest_chain() or 1
        buckets = [{"index": i, "length": n, "height": round(100 * n / longest)} for i, n in enumerate(lengths)]
        sample_keys = []
        for key, positions in m.day_index.items():
            if len(sample_keys) == 6:
                break
            if len(positions):
                sample_keys.append({"key": key, "k": len(positions),
                                    "bucket": m.day_index.hash_string(key, m.day_index.capacity)})
        table = {"size": len(m.day_index), "buckets": m.day_index.capacity,
                 "load": round(m.day_index.load_factor, 2), "used": m.day_index.used_buckets(),
                 "longest": m.day_index.longest_chain(), "resizes": m.day_index.resize_count}

        rooms_table = {"size": len(m.room_index), "buckets": m.room_index.capacity,
                       "load": round(m.room_index.load_factor, 2), "longest": m.room_index.longest_chain()}

        start_building = request.GET.get("from") or "CTC"
        if not m.campus.has_vertex(start_building):
            start_building = m.buildings()[0]
        graph = [{"name": b, "neighbours": m.campus.neighbours(b)} for b in m.buildings()]

        context = {
            "array": array,
            "table": table,
            "buckets": buckets,
            "sample_keys": sample_keys,
            "rooms_table": rooms_table,
            "graph": graph,
            "graph_edges": m.campus.edge_count,
            "bfs": m.campus.bfs(start_building),
            "start_building": start_building,
            "buildings": m.buildings(),
            "metrics": m.metrics,
        }
    return render(request, "reservations/under_the_hood.html", context)


# ---------------------------------------------------------------------------
# 10. Error pages (used when DEBUG = False)
# ---------------------------------------------------------------------------
def page_not_found(request, exception=None):
    return render(request, "reservations/not_found.html",
                  {"title": "Page not found", "message": "That page doesn't exist."}, status=404)


def server_error(request):
    # Rendered without context processors, in case the error came from loading the data.
    return HttpResponseServerError(loader.get_template("500.html").render({}))
