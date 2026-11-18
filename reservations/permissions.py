"""
Who may do what.

EagleSpace has two kinds of accounts:

  * Admins (Django's ``is_staff`` flag), such as admin1: the CFMO office.
    They see every reservation with names, cancel any booking, book on
    behalf of someone else, use Undo, open Under the Hood, and create or
    delete accounts.
  * Students, such as andrew: they browse rooms, book, join waitlists, and
    open or cancel only their own reservations. Other people's bookings
    appear as "Reserved", without names.

Every rule lives here, so the views and templates ask the same questions.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render


def is_admin(user):
    return user.is_authenticated and user.is_staff


def display_name(user):
    """ "Andrew Zapico", or the username if the account has no name."""
    return user.get_full_name() or user.username


def can_see(user, booking):
    """Admins see every booking or waitlist request; students only their own.

    ``booking`` can be a Reservation or a BookingRequest: both have an owner.
    """
    if not user.is_authenticated:
        return False
    return user.is_staff or booking.owner == user.username


def forbidden(request, title, message):
    """The 403 page: signed in, but not allowed to see this."""
    return render(request, "reservations/forbidden.html", {"title": title, "message": message}, status=403)


def admin_required(view):
    """Like @login_required, but students get the 403 page instead of the view."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            return forbidden(request, "Admins only",
                             "This page is for the CFMO admins. You can still book rooms "
                             "and manage your own reservations.")
        return view(request, *args, **kwargs)
    return login_required(wrapper)
