from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.SignInView.as_view(), name="login"),
    path("logout/", views.sign_out, name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("rooms/", views.room_directory, name="rooms"),
    path("rooms/<str:code>/", views.room_schedule, name="room_schedule"),
    path("book/", views.book, name="book"),
    path("reservations/", views.search, name="search"),
    path("reservations/<str:ref>/", views.reservation_detail, name="reservation_detail"),
    path("reservations/<str:ref>/cancel/", views.cancel, name="cancel"),
    path("map/", views.campus_map, name="campus_map"),
    path("help/", views.help_page, name="help"),
    path("accounts/", views.accounts, name="accounts"),
    path("accounts/<str:username>/delete/", views.delete_account, name="delete_account"),
    path("under-the-hood/", views.under_the_hood, name="under_the_hood"),
]
