"use strict";

// Wie in der App „Stundenplan“: Ein neues Datum lädt die Woche sofort neu.
// Ohne Skript bleibt der Knopf „Anzeigen“ sichtbar und erledigt dasselbe.
document.querySelectorAll("[data-ohne-skript]").forEach((el) => { el.hidden = true; });
document.querySelectorAll("[data-sofort]").forEach((el) => {
  el.addEventListener("change", () => {
    if (el.type === "date" && !el.value) return; // halb eingegebenes Datum nicht abschicken
    el.form.requestSubmit();
  });
});
