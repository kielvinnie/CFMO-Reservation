"""
Bridge between Django and the core package.

The running server keeps ONE ReservationManager in memory. The development
server answers requests on several threads, so every access goes through a
lock to stop two requests from changing the structures at the same time.

If reservations.json is changed outside the server (for example by
`python manage.py reset_demo_data`), the next request notices the new file
time and reloads it.
"""

import datetime
import os
import threading
from contextlib import contextmanager

from django.conf import settings
from django.utils import timezone

from core import storage

_lock = threading.RLock()
_manager = None
_warnings = None
_loaded_stamp = None


def data_dir():
    return str(settings.EAGLESPACE_DATA_DIR)


def _reservations_stamp():
    path = os.path.join(data_dir(), storage.RESERVATIONS_FILE)
    try:
        return os.stat(path).st_mtime_ns
    except FileNotFoundError:
        return None


def _load():
    global _manager, _warnings, _loaded_stamp
    _manager, _warnings = storage.build_manager(
        data_dir(),
        enforce_lead_time=getattr(settings, "EAGLESPACE_ENFORCE_LEAD_TIME", True),
        enforce_special_halls=getattr(settings, "EAGLESPACE_ENFORCE_SPECIAL_HALLS", True),
    )
    _loaded_stamp = _reservations_stamp()


def get_manager():
    """Return the shared manager, loading (or reloading) the data folder if needed."""
    with _lock:
        if _manager is None or _reservations_stamp() != _loaded_stamp:
            _load()
        return _manager


@contextmanager
def manager():
    """Use as `with services.manager() as m:` so each request holds the lock."""
    with _lock:
        yield get_manager()


def save():
    """Write the current state to reservations.json."""
    global _loaded_stamp
    with _lock:
        storage.save_manager(get_manager(), data_dir())
        _loaded_stamp = _reservations_stamp()


def warnings():
    get_manager()
    return _warnings


def reset():
    """Forget the in-memory manager (used by tests and the reset command)."""
    global _manager, _warnings, _loaded_stamp
    with _lock:
        _manager = _warnings = _loaded_stamp = None


def today():
    """Today's date, or EAGLESPACE_TODAY if it is set (for a repeatable demo)."""
    fixed = getattr(settings, "EAGLESPACE_TODAY", None)
    if fixed:
        return datetime.date.fromisoformat(str(fixed))
    return timezone.localdate()


def now_minutes():
    """Minutes after midnight right now, in Manila time."""
    now = timezone.localtime()
    return now.hour * 60 + now.minute
