"""
Creates the two demo accounts when you run `python manage.py migrate`:

    admin1 / 1   CFMO admin: sees and cancels every reservation, undo,
                 Under the Hood, and the Accounts page
    andrew / 1   student: books rooms and manages his own reservations

Passwords are stored hashed (PBKDF2), never as plain text. Accounts that
already exist are left alone, so running migrate again changes nothing.
"""

from django.contrib.auth.hashers import make_password
from django.db import migrations

DEMO_PASSWORD = "1"
DEMO_ACCOUNTS = (
    # username, first name, last name, admin?
    ("admin1", "CFMO", "Admin", True),
    ("andrew", "Andrew", "Zapico", False),
)


def create_demo_accounts(apps, schema_editor):
    User = apps.get_model("auth", "User")
    for username, first_name, last_name, is_admin in DEMO_ACCOUNTS:
        if User.objects.filter(username=username).exists():
            continue
        User.objects.create(
            username=username,
            first_name=first_name,
            last_name=last_name,
            password=make_password(DEMO_PASSWORD),
            is_staff=is_admin,
            is_superuser=is_admin,
        )


def remove_demo_accounts(apps, schema_editor):
    User = apps.get_model("auth", "User")
    User.objects.filter(username__in=[account[0] for account in DEMO_ACCOUNTS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "__latest__"),
    ]

    operations = [
        migrations.RunPython(create_demo_accounts, remove_demo_accounts),
    ]
