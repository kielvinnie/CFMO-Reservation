# EagleSpace — Campus Room Reservation System

MSYS 30 final project by Kiel Vinnie Tan Bejasa and Andrew Gabriel Zapico.

EagleSpace takes room reservations for the Loyola Schools, checks them against the CFMO booking rules,
and refuses any booking that overlaps another one in the same room. When a slot is taken it offers
the next free time in the same room or other free rooms, ordered by building hops. Every suggestion passes
the same booking rules as a new booking.

There are two kinds of accounts. **Students** book rooms and manage their own reservations; other
people's bookings show up only as "Reserved". **Admins** (the CFMO office) see every reservation, book
for anyone, cancel any booking, manage accounts, and open Under the Hood. Everyone gets a Campus Map
(rooms by building, and walking directions between two buildings) and a Help page with the CFMO's contact details.

Django is only the front door. All searching, sorting and indexing happens in the `core/` package,
which is plain Python with hand-written data structures and no Django imports. Django's built-in auth
app handles the accounts (usernames and hashed passwords in `db.sqlite3`); reservations stay in our own
structures and are saved to `data/reservations.json`.

---

## Run it in VS Code (Windows)

1. In VS Code, **File → Open Workspace from File…** and open `EagleSpace.code-workspace`
   (or double-click it in File Explorer). It holds the run configs, tasks and settings.
2. Install the recommended extensions when VS Code asks (Python, Python Debugger, Django).
3. If VS Code asks for an interpreter, pick `.\venv\Scripts\python.exe`
   (**Ctrl+Shift+P → Python: Select Interpreter**).
4. Press **F5** and choose **EagleSpace: Run server**.
   Or use **Terminal → Run Task… → EagleSpace: Run server**.
   Both run `python manage.py migrate` first, which creates the accounts the first time
   and does nothing after that.
5. Open <http://127.0.0.1:8000/> and sign in (see **Accounts** below).

From the terminal instead:

```powershell
venv\Scripts\activate
python manage.py migrate      # once: creates the account tables and the demo accounts
python manage.py runserver
```

- If PowerShell won't run `activate`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once,
  or skip activation: `venv\Scripts\python.exe manage.py runserver`.
- Django 6.1 is already installed in `venv`. On another computer:
  `python -m venv venv`, activate it, then `pip install -r requirements.txt`.
- If you skip `migrate`, the sign-in page shows a reminder instead of crashing.

## Accounts

`python manage.py migrate` creates two demo accounts (both with password **1**):

| Username | Role | Can do |
|---|---|---|
| `admin1` | Admin (CFMO) | Everything below, plus: see every reservation with names, book for anyone, cancel any booking, **Accounts** (create or delete accounts, in the account menu at the top right), **Under the Hood** |
| `andrew` | Student | Browse rooms and schedules, book (as himself), **My reservations**, cancel his own bookings, **Map**, **Help** |

- Students see other people's bookings as **Reserved** (time only, no names), and get a "someone else's
  reservation" page if they open one by its link. The rules are all in `reservations/permissions.py`.
- Admins make more accounts on the **Accounts** page. The demo accepts short passwords like `1`;
  Django stores only a salted PBKDF2 hash, never the password itself.
- To hide the demo-account buttons on the sign-in page, set `EAGLESPACE_SHOW_DEMO_ACCOUNTS = False`.

## Before the presentation

```powershell
python manage.py reset_demo_data
```

This replaces the reservations with fresh sample bookings around today's date and prints a demo script
(accounts are not touched):

1. Sign in as **andrew** (student). His dashboard shows his own bookings; on the CTC 102 schedule other
   people's bookings say only "Reserved".
2. Book **CTC 102** on the first bookable day, **2:00–3:00 PM**. It clashes with the 1:30–2:30 PM booking,
   and EagleSpace offers **2:30–3:30 PM** (the example from our proposal) plus other free rooms.
3. Sign out and sign in as **admin1**. Open the 1:30 PM booking and cancel it: the slot is free again,
   so andrew's 2:00–3:00 PM request now goes through.
4. Open **Map**: pick PLDT-CTC Building to drop a pin on it and see its rooms, then get walking
   directions from CTC to Gonzaga.
5. Open **Help**, then (as admin1) **Under the Hood** and **Accounts**.

To freeze the date for a repeatable demo, set `EAGLESPACE_TODAY = '2026-12-01'` in
`cfmo_portal/settings.py`. `python manage.py reset_demo_data --empty` clears everything.

## Tests

```powershell
python manage.py test
```

Runs all 104 tests: 65 for the core (`tests/`) and 39 for the screens, links, sign-in and permissions
(`reservations/tests.py`).
The **Testing** panel in VS Code (beaker icon) runs the core tests on their own.

## Benchmarks (for the complexity analysis)

```powershell
python benchmarks/benchmark.py          # about half a minute
python benchmarks/benchmark.py --quick  # a few seconds
```

Prints Markdown tables (merge sort, dynamic array appends, hash lookup vs. linear scan) and saves
`benchmarks/results.csv`. With `pip install matplotlib` it also saves charts as PNG files.

---

## Where everything is

```
CFMO Reservation/
├── manage.py
├── cfmo_portal/            Django project settings and root URLs
├── core/                   ← the algorithms and data structures (no Django)
│   ├── dynamic_array.py    DynamicArray: every reservation record           (proposal)
│   ├── hash_table.py       HashTable: "ROOM|DATE" → that day's bookings      (proposal)
│   ├── searching.py        linear search                                     (proposal)
│   ├── sorting.py          merge sort                                        (proposal)
│   ├── graph.py            Graph + BFS: other free rooms, by building hops (added)
│   ├── validation.py       CFMO booking rules
│   ├── manager.py          ReservationManager: ties everything together
│   ├── models.py           Room, BookingRequest, Reservation
│   ├── storage.py          JSON load/save (atomic writes)
│   └── timeutil.py         minutes-after-midnight helpers
├── reservations/           Django app: views, forms, templates, CSS
│   ├── permissions.py      who may do what (admin vs. student)
│   ├── middleware.py       "run migrate" page if the account tables are missing
│   └── migrations/         creates the demo accounts admin1 and andrew
├── data/                   rooms.json, buildings.json, holidays.json, reservations.json
├── db.sqlite3              accounts only (made by `python manage.py migrate`)
├── tests/                  core unit tests
├── benchmarks/             benchmark.py
└── EagleSpace.code-workspace   VS Code run/debug configs, tasks, settings
```

## Data structures and algorithms

| What | File | Used for | Time |
|---|---|---|---|
| Dynamic array **(proposal)** | `core/dynamic_array.py` | Every reservation (ES-0007 is index 6); each room's bookings for a day; the BFS frontier | O(1) index; O(1) amortised append, O(n) on a resize |
| Hash table, chaining through linked lists **(proposal)** | `core/hash_table.py` | Room + date → that day's bookings; room code → room; username → booking counts (Accounts page); the graph's adjacency list | O(1) average, O(n) worst |
| Linear search **(proposal)** | `core/searching.py` | Search by room/date/requester; conflict check over k bookings; room filters; next free slot | O(n) / O(k) |
| Merge sort **(proposal)** | `core/sorting.py` | Every ordered list: by date/time, room or participants; each room's day; the next five bookings; rooms A–Z | O(m log m) for m records |
| Graph + BFS (added) | `core/graph.py` | Other free rooms, ordered by building hops (built from the hash table and dynamic array) | O(V + E), plus O(r · k) to check r rooms |

Only these are used: the four from the proposal, plus the graph and BFS for other free rooms. Python's
`list` is only used as a raw fixed-size block inside these classes. `dict`, `set`, `sorted()`,
`list.sort()`, `heapq`, `bisect` and `collections` are never used for searching, sorting or indexing.

## Complexity of each operation

n = reservations, k = bookings in one room on one day, m = records being sorted, r = rooms checked for
a suggestion, V/E = buildings/links.

| Operation | Time |
|---|---|
| Append to the reservation array alone | O(1) amortised; O(n) when it resizes |
| Hash lookup (room + date, or room code) | O(1) average; O(n) worst case |
| Conflict scan after the hash lookup | O(k) |
| Update the room/date index after a booking (merge sort of that day) | O(k log k) |
| Search all reservations | O(n) |
| Sort m search results | O(m log m) |
| Save all reservations to JSON | O(n), assuming each record has a bounded size |
| Next free slot in the same room (rule-checked) | O(k) |
| Other free rooms: BFS, then rule and conflict checks | O(V + E) + O(r · k) |

A confirmed booking is therefore not O(1) or just O(k) overall: it is the lookups and O(k) scan, plus
O(k log k) to update the index and O(n) to save the file.

## Screens

| # | Screen | URL | Who |
|---|---|---|---|
| 0 | Sign in | `/login/` | everyone |
| 1 | Dashboard (admin view or student view) | `/` | both |
| 2 | Room directory | `/rooms/` | both |
| 3 | Room schedule | `/rooms/CTC 102/?date=2026-11-23` | both (students see others as "Reserved") |
| 4 | New reservation | `/book/` | both |
| 5 | Booking result (confirmation or conflict) | after submitting the form | both |
| 6 | Search and sort: all reservations / My reservations | `/reservations/` | both |
| 7 | Reservation details, cancel | `/reservations/ES-0001/` | admins; students for their own |
| 8 | Campus Map: Google map with a pin per building, its rooms, walking directions | `/map/` | both |
| 9 | Help: CFMO contacts, office hours, common questions | `/help/` | both |
| 10 | Accounts | `/accounts/` | admins |
| 11 | Under the Hood | `/under-the-hood/` | admins |
| 12 | Not-found, not-allowed and "run migrate" pages | as needed | — |

## Booking rules (from the CFMO guidelines)

- Every field filled in except the event title (requester, office/organization/class, purpose, ...);
  the room must exist.
- 7:30 AM to 9:00 PM, same day, 30-minute steps; end after start.
- Participants between 1 and the room's capacity.
- At least 3 clear working days ahead and at most one month ahead (Sundays and holidays don't count).
- No bookings on Sundays or holidays.
- No classes on Tuesdays and Fridays, 5:00–6:30 PM (co-curricular hour).
- Escaler Hall, Faura AVR and Ching Tan Room: no regular classes, at least two-thirds full.
- No overlap with another booking in the same room; back-to-back is allowed.
- A booking can be cancelled until it ends; after that it stays on the record.

Turn rules off for testing in `cfmo_portal/settings.py`:
`EAGLESPACE_ENFORCE_LEAD_TIME` and `EAGLESPACE_ENFORCE_SPECIAL_HALLS`.

## Data files

- `rooms.json`: the 127 rooms in the CFMO "Venue & Equipment – LS Facilities" list that have a capacity
  (the LS Promenade has none, so it is left out).
- `buildings.json`: each building's full name and location (latitude, longitude) from Google Maps, and
  which buildings are next to each other (the distance in metres is kept for reference). Links were made
  by a rule, not by hand: buildings within 145 m are linked, any cut-off group is joined by its shortest
  link, and the three places with no Google Maps place (Bellarmine Field, SEC Field, the SS/SEC Foyers,
  marked `estimated`) link to their two nearest buildings. A test checks that BFS reaches every building
  from every other one.
- `holidays.json`: fixed-date Philippine holidays; add special non-working days and university holidays.
- `reservations.json`: written after every change. Each booking keeps the username of the account that
  made it (`owner`). It is saved to a temporary file first and then swapped
  in, so a crash can't leave half a file. If it can't be read, EagleSpace starts empty and keeps the broken
  file as `reservations.broken.json`.

## Design notes

- **Reference numbers are array positions.** ES-0007 is index 6, so finding a reservation is O(1).
  Records are never deleted (cancelled ones are marked), so positions stay valid.
- **Only the proposal's four, plus the graph.** The dynamic array, hash table (chaining through linked
  lists, as the proposal says), linear search and merge sort do all the work. The graph and BFS were added
  beyond the proposal; they are built from the same structures and suggest other free rooms.
- **BFS orders by building hops, not distance.** Same building first, then buildings one link away, and so
  on. Every link counts the same, and the metres in `buildings.json` aren't used, so a "1 hop" building
  isn't always the shortest walk.
- **Suggestions follow the booking rules.** Before a slot or room is offered, it goes through the same
  validation as a new booking (for example, a class is never offered the Tuesday/Friday 5:00–6:30 PM
  co-curricular hour).
- **Each room's day stays sorted by start time.** A new booking is appended to that day's dynamic array,
  which is then merge-sorted (k is at most 27 half-hour slots, so this is cheap). The free-slot finder
  then walks the day once from the front.
- **Rooms live in a hash table** keyed by room code, so looking one up is O(1) on average; a merge-sorted
  copy gives the A–Z list.
- **Merge sort for every ordering.** It is stable and always O(m log m), so ties keep their order. It
  sorts a copy, so the original array positions used by the hash table never change.
- **One manager, one lock.** The development server handles requests on several threads, so every
  request locks the manager while it reads or changes it.
- **The Campus Map uses Google Maps.** Picking a building drops a pin on its location in an embedded
  Google map (no API key needed); "Find the way" opens Google's walking directions between two buildings. The OrSem campus map is linked too, since it can't be embedded.
- **Help page details** come from CFMO memos and the Ateneo directory; update
  `reservations/templates/reservations/help.html` if they change.
- **Accounts use Django's database; reservations don't.** Passwords need proper hashing and sessions,
  which Django's auth app does well. Every booking stores its owner's username, and
  `reservations/permissions.py` decides who sees what. A deleted account's bookings stay on the calendar.
- **Students can't book under another name.** The requester field is locked to their account's name
  (a disabled Django field ignores whatever the browser sends).
