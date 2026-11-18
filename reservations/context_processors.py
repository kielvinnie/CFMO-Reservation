"""Values every template can use: the signed-in role, the undo button's label, today's date, data warnings."""

from . import services
from .permissions import display_name, is_admin


def eaglespace(request):
    user = getattr(request, "user", None)
    admin = user is not None and is_admin(user)
    signed_in = user is not None and user.is_authenticated
    undo_label = ""
    if admin:                                  # only admins have an Undo button
        with services.manager() as m:
            undo_label = m.next_undo_label()
    match = getattr(request, "resolver_match", None)
    return {
        "is_admin": admin,
        "display_name": display_name(user) if signed_in else "",
        "undo_label": undo_label,
        "today": services.today(),
        "data_warnings": services.warnings() if signed_in else (),
        "current_page": match.url_name if match else "",
    }
