"""Values every template can use: the signed-in role, today's date, data warnings."""

from . import services
from .permissions import display_name, is_admin


def eaglespace(request):
    user = getattr(request, "user", None)
    admin = user is not None and is_admin(user)
    signed_in = user is not None and user.is_authenticated
    match = getattr(request, "resolver_match", None)
    return {
        "is_admin": admin,
        "display_name": display_name(user) if signed_in else "",
        "today": services.today(),
        "data_warnings": services.warnings() if signed_in else (),
        "current_page": match.url_name if match else "",
    }
