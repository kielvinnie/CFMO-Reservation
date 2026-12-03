"""
Records used by the core: rooms, booking requests and reservations.
Each record can convert itself to and from a plain dict for
the JSON file.
"""

from .timeutil import hhmm, iso, span, to_minutes

# Purposes follow the "Nature of Event" choices on the CFMO HE Reservation Form.
PURPOSES = (
    "Class",
    "Film Viewing",
    "Meeting / General Assembly",
    "Talk / Symposium",
    "Seminar / Workshop",
    "Exhibit",
    "Rehearsal",
    "Performance",
    "Reception",
    "Others",
)

CONFIRMED = "confirmed"
CANCELLED = "cancelled"


class Room:
    """A bookable venue from the CFMO "Venue & Equipment - LS Facilities" list."""

    __slots__ = ("code", "name", "building", "room_type", "capacity", "aircon", "equipment", "special")

    def __init__(self, code, building, room_type, capacity, aircon=True, equipment="", name="", special=False):
        self.code = " ".join(str(code).split())
        self.name = name or self.code
        self.building = building
        self.room_type = room_type
        self.capacity = int(capacity)
        self.aircon = bool(aircon)
        self.equipment = equipment
        # Escaler Hall, Faura AVR and Ching Tan Room have extra CFMO rules.
        self.special = bool(special)

    @property
    def label(self):
        """Code plus friendly name when they differ, e.g. "SOM 111 (Ching Tan Room)"."""
        return self.code if self.name == self.code else f"{self.code} ({self.name})"

    @classmethod
    def from_dict(cls, data):
        return cls(
            code=data["code"],
            building=data["building"],
            room_type=data.get("type", "Classroom"),
            capacity=data["capacity"],
            aircon=data.get("aircon", True),
            equipment=data.get("equipment", ""),
            name=data.get("name", ""),
            special=data.get("special", False),
        )

    def to_dict(self):
        data = {
            "code": self.code,
            "building": self.building,
            "type": self.room_type,
            "capacity": self.capacity,
            "aircon": self.aircon,
            "equipment": self.equipment,
        }
        if self.name != self.code:
            data["name"] = self.name
        if self.special:
            data["special"] = True
        return data

    def __repr__(self):
        return f"Room({self.code!r}, capacity={self.capacity})"


class BookingRequest:
    """What a user asks for before it becomes a confirmed reservation.

    ``owner`` is the username of the account that made the request. It is not
    typed into the form: the web layer fills it in from whoever is signed in,
    and it decides who may see the details and cancel the booking.
    """

    __slots__ = ("room", "date", "start", "end", "requester", "participants", "purpose", "organization", "title",
                 "owner")

    def __init__(self, room, date, start, end, requester, participants, purpose, organization="", title="",
                 owner=""):
        self.room = " ".join(str(room).split()) if room else ""
        self.date = iso(date) if date else ""
        self.start = to_minutes(start) if start not in (None, "") else None
        self.end = to_minutes(end) if end not in (None, "") else None
        self.requester = (requester or "").strip()
        self.participants = int(participants) if participants not in (None, "") else None
        self.purpose = purpose or ""
        self.organization = (organization or "").strip()
        self.title = (title or "").strip()
        self.owner = (owner or "").strip()

    @property
    def duration(self):
        return self.end - self.start

    def form_data(self):
        """Only the fields a person types into the booking form (no owner)."""
        return {
            "room": self.room,
            "date": self.date,
            "start": hhmm(self.start),
            "end": hhmm(self.end),
            "requester": self.requester,
            "participants": self.participants,
            "purpose": self.purpose,
            "organization": self.organization,
            "title": self.title,
        }

    def to_dict(self):
        data = self.form_data()
        data["owner"] = self.owner
        return data

    @classmethod
    def from_dict(cls, data):
        return cls(
            room=data["room"],
            date=data["date"],
            start=data["start"],
            end=data["end"],
            requester=data["requester"],
            participants=data["participants"],
            purpose=data["purpose"],
            organization=data.get("organization", ""),
            title=data.get("title", ""),
            owner=data.get("owner", ""),          # files saved before accounts existed have none
        )

    def __repr__(self):
        return f"BookingRequest({self.room!r}, {self.date}, {span(self.start, self.end)})"


class Reservation:
    """A booking stored in the reservation array.

    ``number`` is the 1-based position in the array, so ES-0007 lives at
    index 6 and can be fetched in O(1).
    """

    __slots__ = ("number", "room", "date", "start", "end", "requester", "participants",
                 "purpose", "organization", "title", "owner", "status", "created_at")

    def __init__(self, number, request, created_at, status=CONFIRMED):
        self.number = number
        self.room = request.room
        self.date = request.date
        self.start = request.start
        self.end = request.end
        self.requester = request.requester
        self.participants = request.participants
        self.purpose = request.purpose
        self.organization = request.organization
        self.title = request.title
        self.owner = request.owner              # username of the account that booked it
        self.status = status
        self.created_at = created_at

    @property
    def ref(self):
        return f"ES-{self.number:04d}"

    @property
    def is_active(self):
        return self.status == CONFIRMED

    @property
    def duration(self):
        return self.end - self.start

    @property
    def time_range(self):
        return span(self.start, self.end)

    def as_request(self):
        return BookingRequest(self.room, self.date, self.start, self.end, self.requester,
                              self.participants, self.purpose, self.organization, self.title, self.owner)

    def to_dict(self):
        data = self.as_request().to_dict()
        data.update({
            "ref": self.ref,
            "status": self.status,
            "created_at": self.created_at,
        })
        return data

    @classmethod
    def from_dict(cls, data, number):
        return cls(
            number=number,
            request=BookingRequest.from_dict(data),
            created_at=data.get("created_at", ""),
            status=data.get("status", CONFIRMED),
        )

    def __repr__(self):
        return f"Reservation({self.ref}, {self.room!r}, {self.date}, {self.time_range}, {self.status})"


class Building:
    """A building on the Campus Map: its code (as used by rooms), full name and location."""

    __slots__ = ("code", "name", "lat", "lng")

    def __init__(self, code, name="", lat=None, lng=None):
        self.code = code
        self.name = name or code
        self.lat = float(lat) if lat is not None else None
        self.lng = float(lng) if lng is not None else None

    @property
    def has_location(self):
        return self.lat is not None and self.lng is not None

    @property
    def location(self):
        """ "14.6394929,121.0769249", the form Google Maps links expect."""
        return f"{self.lat},{self.lng}" if self.has_location else ""

    @classmethod
    def from_dict(cls, data):
        return cls(data["code"], data.get("name", ""), data.get("lat"), data.get("lng"))

    def __repr__(self):
        return f"Building({self.code!r}, {self.name!r})"
