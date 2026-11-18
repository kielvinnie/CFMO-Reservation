"""
python manage.py reset_demo_data          -> fresh sample bookings around today
python manage.py reset_demo_data --empty  -> no reservations at all

Run it on the morning of the presentation so the sample bookings line up with
the real date. A running server picks up the new file on its next request.
"""

from django.core.management.base import BaseCommand

from core.timeutil import nice_date, span
from reservations import demo_data, services


class Command(BaseCommand):
    help = "Replace data/reservations.json with sample bookings around today's date."

    def add_arguments(self, parser):
        parser.add_argument("--empty", action="store_true", help="Start with no reservations instead.")
        parser.add_argument("--seed", type=int, default=30, help="Random seed for the sample data.")

    def handle(self, *args, **options):
        folder = services.data_dir()
        if options["empty"]:
            demo_data.write_empty(folder)
            services.reset()
            self.stdout.write(self.style.SUCCESS("Cleared every reservation and waitlist."))
            return

        today = services.today()
        manager, demo_day = demo_data.write_demo(folder, today, options["seed"])
        services.reset()
        confirmed, cancelled = manager.counts()
        demo_iso = demo_day.isoformat()
        clash = None
        for booking in manager.day_schedule("CTC 102", demo_iso):
            if booking.start == 13 * 60 + 30:
                clash = booking
        self.stdout.write(self.style.SUCCESS(
            f"Created {len(manager.records)} sample reservations ({confirmed} confirmed, {cancelled} cancelled)."))
        self.stdout.write("")
        self.stdout.write("Demo script (accounts: admin1 / 1 and andrew / 1, made by `python manage.py migrate`):")
        self.stdout.write(f"  1. Sign in as andrew. Book CTC 102 on {nice_date(demo_day)} from 2:00 to 3:00 PM.")
        if clash:
            self.stdout.write(f"     It clashes with {clash.ref} ({span(clash.start, clash.end)}); "
                              "EagleSpace offers 2:30-3:30 PM and nearby rooms.")
        self.stdout.write("  2. Join the waitlist: andrew is #2, behind Bea Tan (1:30-2:00 PM).")
        if clash:
            self.stdout.write(f"  3. Sign out, sign in as admin1 and cancel {clash.ref}: "
                              "Bea Tan and andrew are both booked automatically.")
        self.stdout.write("  4. As admin1, press Undo, then open Under the Hood and Accounts.")
