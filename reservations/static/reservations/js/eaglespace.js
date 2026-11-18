// EagleSpace — small page helpers. Every page works without JavaScript;
// these only add convenience.
(function () {
  "use strict";

  // Close buttons on message banners.
  document.querySelectorAll("[data-dismiss]").forEach(function (button) {
    button.addEventListener("click", function () {
      var alert = button.closest(".alert");
      if (alert) alert.remove();
    });
  });

  // Account menu in the top bar: close it on a click outside or Escape.
  var menu = document.querySelector(".user-menu");
  if (menu) {
    document.addEventListener("click", function (event) {
      if (menu.open && !menu.contains(event.target)) menu.open = false;
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && menu.open) {
        menu.open = false;
        menu.querySelector("summary").focus();
      }
    });
  }

  // Sign-in page: clicking a demo account fills in its username and password.
  document.querySelectorAll("[data-fill-username]").forEach(function (button) {
    button.addEventListener("click", function () {
      var username = document.getElementById("id_username");
      var password = document.getElementById("id_password");
      if (!username || !password) return;
      username.value = button.getAttribute("data-fill-username");
      password.value = button.getAttribute("data-fill-password");
      document.querySelectorAll("[data-fill-username]").forEach(function (other) {
        other.classList.toggle("is-picked", other === button);
      });
      password.focus();
    });
  });

  // Ask before cancelling a reservation.
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) event.preventDefault();
    });
  });

  // On the booking form, move the end time along with the start time
  // (keeping the same length), so the end is never before the start.
  var start = document.getElementById("id_start");
  var end = document.getElementById("id_end");
  function toMinutes(value) {
    if (!value) return null;
    var parts = value.split(":");
    return parseInt(parts[0], 10) * 60 + parseInt(parts[1], 10);
  }
  function toText(minutes) {
    var h = Math.floor(minutes / 60), m = minutes % 60;
    return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m;
  }
  if (start && end) {
    var previousStart = toMinutes(start.value);
    start.addEventListener("change", function () {
      var s = toMinutes(start.value), e = toMinutes(end.value);
      if (s === null) return;
      var length = (previousStart !== null && e !== null && e > previousStart) ? e - previousStart : 60;
      end.value = toText(Math.min(s + length, 21 * 60));
      previousStart = s;
    });
  }
})();
