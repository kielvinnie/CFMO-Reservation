"""
Reading and writing the JSON files in the data folder.

    rooms.json          the 127 LS rooms from the CFMO venue list (read-only)
    buildings.json      which buildings are next to each other (campus graph)
    holidays.json       dates that don't count as working days
    reservations.json   every reservation (written after each change)

JSON loading uses Python dicts and lists, which is fine: they only carry data
in and out. All searching, sorting and indexing happens in the core structures.
"""

import json
import os
import tempfile

from .dynamic_array import DynamicArray
from .hash_table import HashTable
from .manager import ReservationManager
from .models import CANCELLED, CONFIRMED, Building, Reservation, Room

ROOMS_FILE = "rooms.json"
BUILDINGS_FILE = "buildings.json"
HOLIDAYS_FILE = "holidays.json"
RESERVATIONS_FILE = "reservations.json"


def read_json(path, default=None):
    """Return the parsed file, or ``default`` if it does not exist."""
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json_atomic(path, data):
    """Write to a temporary file first, then swap it in.

    If the program stops halfway through, the old file is still intact.
    """
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    handle, temp_path = tempfile.mkstemp(dir=folder, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=2, ensure_ascii=False)
            out.write("\n")
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def load_rooms(data_dir):
    items = read_json(os.path.join(data_dir, ROOMS_FILE))
    if items is None:
        raise FileNotFoundError(f"{ROOMS_FILE} is missing from {data_dir}.")
    return DynamicArray.from_iterable(Room.from_dict(item) for item in items)


def load_edges(data_dir):
    data = read_json(os.path.join(data_dir, BUILDINGS_FILE), default={}) or {}
    # Each edge is [building, building] or [building, building, metres].
    return DynamicArray.from_iterable(tuple(edge[:3]) for edge in data.get("edges", []))


def load_buildings(data_dir):
    """Building code -> Building (full name and Campus Map position), in a hash table."""
    data = read_json(os.path.join(data_dir, BUILDINGS_FILE), default={}) or {}
    places = HashTable(32)
    for item in data.get("buildings", []):
        building = Building.from_dict(item)
        places.put(building.code, building)
    return places


def load_holidays(data_dir):
    data = read_json(os.path.join(data_dir, HOLIDAYS_FILE), default={}) or {}
    return DynamicArray.from_iterable(item["date"] for item in data.get("holidays", []))


def build_manager(data_dir, **options):
    """Create a ReservationManager from the data folder.

    Returns (manager, warnings). A broken reservations file never stops the
    app: it is renamed to reservations.broken.json and EagleSpace starts empty.
    """
    warnings = DynamicArray()
    manager = ReservationManager(load_rooms(data_dir), load_edges(data_dir), load_holidays(data_dir), **options)
    manager.places = load_buildings(data_dir)

    path = os.path.join(data_dir, RESERVATIONS_FILE)
    try:
        state = read_json(path, default=None)
    except (json.JSONDecodeError, UnicodeDecodeError):
        broken = os.path.join(data_dir, "reservations.broken.json")
        os.replace(path, broken)
        warnings.append("reservations.json could not be read, so EagleSpace started empty. "
                        "The unreadable file was kept as reservations.broken.json.")
        state = None

    if state and not (isinstance(state, dict) and isinstance(state.get("reservations", []), list)):
        broken = os.path.join(data_dir, "reservations.broken.json")
        os.replace(path, broken)
        warnings.append("reservations.json isn't laid out as EagleSpace expects, so EagleSpace started empty. "
                        "The file was kept as reservations.broken.json.")
        state = None
    if state:
        load_state(manager, state, warnings)
    return manager, warnings


def load_state(manager, state, warnings=None):
    """Fill ``manager`` from the dict produced by ``ReservationManager.to_state``."""
    if warnings is None:
        warnings = DynamicArray()
    for item in state.get("reservations", []):
        try:
            record = Reservation.from_dict(item, number=len(manager.records) + 1)
        except (KeyError, ValueError, TypeError, AttributeError) as error:
            warnings.append(f"Skipped an unreadable reservation ({error}).")
            continue
        if record.end <= record.start:
            warnings.append(f"Skipped {record.ref}: it ends before it starts.")
            continue
        if record.status not in (CONFIRMED, CANCELLED):
            warnings.append(f"Skipped {record.ref}: unknown status “{record.status}”.")
            continue
        if manager.find_room(record.room, record=False) is None:
            warnings.append(f"{record.ref} uses an unknown room, {record.room}.")
        if not manager.import_reservation(record):
            warnings.append(f"{record.ref} overlapped an earlier booking, so it was marked cancelled.")
    return warnings


def save_manager(manager, data_dir):
    """Write every reservation to reservations.json. O(n) for n reservations."""
    write_json_atomic(os.path.join(data_dir, RESERVATIONS_FILE), manager.to_state())
