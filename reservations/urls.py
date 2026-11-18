from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.SignInView.as_view(), name="login"),
    path("logout/", views.sign_out, name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("rooms/", views.room_directory, name="rooms"),
    path("rooms/<str:code>/", views.room_schedule, name="room_schedule"),
    path("book/", views.book, name="book"),
    path("book/waitlist/", views.join_waitlist, name="join_waitlist"),
    path("reservations/", views.search, name="search"),
    path("reservations/<str:ref>/", views.reservation_detail, name="reservation_detail"),
    path("reservations/<str:ref>/cancel/", views.cancel, name="cancel"),
    path("undo/", views.undo, name="undo"),
    path("accounts/", views.accounts, name="accounts"),
    path("accounts/<str:username>/delete/", views.delete_account, name="delete_account"),
    path("under-the-hood/", views.under_the_hood, name="under_the_hood"),
]
