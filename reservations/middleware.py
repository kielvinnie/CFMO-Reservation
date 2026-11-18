"""
A friendly page for a missed setup step.

Accounts live in db.sqlite3, whose tables are created by
`python manage.py migrate`. If someone runs the server without migrating
first, signing in would crash with "no such table: auth_user". This
middleware catches that one error and shows how to fix it instead.
"""

from django.db.utils import OperationalError, ProgrammingError
from django.http import HttpResponse
from django.template import loader


def is_missing_table(exception):
    """True for SQLite's "no such table" (and PostgreSQL's "does not exist") errors."""
    text = str(exception).lower()
    return isinstance(exception, (OperationalError, ProgrammingError)) and (
        "no such table" in text or "does not exist" in text)


class SetupCheckMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not is_missing_table(exception):
            return None                 # let Django handle every other error
        # Rendered without context processors: they would touch the missing tables again.
        page = loader.get_template("setup_required.html").render({"error": str(exception)})
        return HttpResponse(page, status=503)
