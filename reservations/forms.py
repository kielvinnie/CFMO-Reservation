"""
Forms: the booking form and the admin's new-account form.

Django's form fields check formats (a real date, a real time, a whole
number). The CFMO rules (hours, lead time, capacity, ...) are checked by the
core, and their messages are attached to the matching field with
`apply_violations`, so every error appears beside the field that caused it.
"""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.validators import UnicodeUsernameValidator

from core.dynamic_array import DynamicArray
from core.hash_table import HashTable
from core.models import PURPOSES, BookingRequest


class ReservationForm(forms.Form):
    room = forms.ChoiceField(label="Room")
    date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    start = forms.TimeField(
        label="Start time",
        widget=forms.TimeInput(attrs={"type": "time", "step": 1800, "min": "07:30", "max": "21:00"},
                               format="%H:%M"))
    end = forms.TimeField(
        label="End time",
        widget=forms.TimeInput(attrs={"type": "time", "step": 1800, "min": "07:30", "max": "21:00"},
                               format="%H:%M"))
    requester = forms.CharField(
        label="Requester", max_length=80,
        widget=forms.TextInput(attrs={"placeholder": "Point person's full name", "autocomplete": "name"}))
    organization = forms.CharField(
        label="Office, organization or class", max_length=120,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Math Society or MSYS 30 class"}))
    participants = forms.IntegerField(
        label="Number of participants", min_value=1, max_value=10000,
        widget=forms.NumberInput(attrs={"placeholder": "e.g. 35"}))
    purpose = forms.ChoiceField(label="Purpose")
    title = forms.CharField(
        label="Event title", max_length=120, required=False,
        widget=forms.TextInput(attrs={"placeholder": "Optional"}))

    def __init__(self, *args, rooms=(), buildings=(), requester=None, **kwargs):
        """``requester``: for students, their own name. The field is then locked."""
        super().__init__(*args, **kwargs)
        # Room dropdown grouped by building ("CTC" -> CTC 102, CTC 103, ...).
        # `rooms` and `buildings` both arrive A-Z from merge sort; a hash table
        # collects each building's rooms.
        groups = HashTable(32)                     # building -> DynamicArray of (code, label)
        for room in rooms:
            options = groups.get(room.building)
            if options is None:
                options = DynamicArray()
                groups.put(room.building, options)
            options.append((room.code, f"{room.label} · {room.capacity} seats"))
        choices = [("", "Choose a room")]
        for building in buildings:
            options = groups.get(building)
            if options is not None:
                choices.append((building, options.to_list()))
        self.fields["room"].choices = choices
        self.fields["purpose"].choices = [("", "Choose a purpose")] + [(p, p) for p in PURPOSES]
        if requester is not None:
            # A disabled field ignores whatever the browser sends and keeps
            # this value, so a student can't book under someone else's name.
            self.fields["requester"].disabled = True
            self.initial["requester"] = requester
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "input")

    def to_request(self, owner=""):
        """The cleaned form as a BookingRequest, owned by the signed-in account."""
        data = self.cleaned_data
        return BookingRequest(
            room=data["room"], date=data["date"], start=data["start"], end=data["end"],
            requester=data["requester"], participants=data["participants"], purpose=data["purpose"],
            organization=data["organization"], title=data.get("title", ""), owner=owner,
        )

    def apply_violations(self, violations):
        """Attach each core rule violation to its field (or to the whole form)."""
        for violation in violations:
            field = violation.field if violation.field in self.fields else None
            self.add_error(field, violation.message)


class AccountForm(forms.Form):
    """New account, made by an admin on the Accounts page."""

    ROLES = (
        ("student", "Student"),
        ("admin", "Admin"),
    )

    username = forms.CharField(
        max_length=150, validators=[UnicodeUsernameValidator()],
        help_text="Used to sign in. Letters, numbers and @ . + - _ only.",
        widget=forms.TextInput(attrs={"placeholder": "e.g. kiel", "autocomplete": "off",
                                      "autocapitalize": "none", "spellcheck": "false"}))
    first_name = forms.CharField(label="First name", max_length=150,
                                 widget=forms.TextInput(attrs={"placeholder": "e.g. Kiel"}))
    last_name = forms.CharField(label="Last name", max_length=150,
                                widget=forms.TextInput(attrs={"placeholder": "e.g. Bejasa"}))
    role = forms.ChoiceField(label="Role", choices=ROLES, initial="student")
    password1 = forms.CharField(label="Password", strip=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Type the password again", strip=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "input")

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(f"The username “{username}” is already taken.")
        return username

    def clean(self):
        data = super().clean()
        first, second = data.get("password1"), data.get("password2")
        if first and second and first != second:
            self.add_error("password2", "The two passwords don't match.")
        return data

    def save(self):
        """Create the account. Django stores only a salted hash of the password."""
        data = self.cleaned_data
        admin = data["role"] == "admin"
        return get_user_model().objects.create_user(
            username=data["username"], password=data["password1"],
            first_name=data["first_name"].strip(), last_name=data["last_name"].strip(),
            is_staff=admin, is_superuser=admin,
        )
