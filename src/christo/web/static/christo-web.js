/* Christophorus Web: Theme-Auswahl, Tabellen (Tabulator), Suche, Dialog, Belege ablegen,
   Abgleich mit der TUI. Welche Tabelle entsteht, entscheidet data-ansicht am .app-Element. */
(function () {
  "use strict";

  // htmx uebernimmt class und style eines ausgetauschten Elements erst nach der Settle-Pause.
  // Bis dahin traegt der neue #dialog die Attribute des leeren Platzhalters, also keine
  // Klasse "dialog-hintergrund" - der Dialog blitzte fuer einen Augenblick unten links im
  // Seitenfluss auf. Uebergaenge per CSS nutzt die Seite nicht, das Nachziehen braucht sie nicht.
  if (window.htmx) htmx.config.attributesToSettle = [];

  var app = document.querySelector(".app");
  if (!app) return;
  var ansicht = app.dataset.ansicht || "";
  var jahr = app.dataset.jahr;
  var monat = app.dataset.monat;

  // --- Theme ---------------------------------------------------------------
  var auswahl = document.getElementById("theme");
  if (auswahl && window.WebThemes) {
    auswahl.innerHTML = WebThemes.selectable
      .map(function (t) {
        return '<option value="' + t.name + '">' + t.title + (WebThemes.dark[t.name] ? "" : " (hell)") + "</option>";
      })
      .join("");
    auswahl.value = document.documentElement.getAttribute("data-web-theme");
    auswahl.addEventListener("change", function () {
      WebThemes.apply(auswahl.value);
      try { localStorage.setItem("christo-theme", auswahl.value); } catch (e) { /* ohne Speicher weiter */ }
    });
  }

  // --- Suche ---------------------------------------------------------------
  var begriff = "";
  function escapeHtml(text) {
    return String(text == null ? "" : text).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }
  function markiere(text) {
    var roh = escapeHtml(text);
    if (!begriff) return roh;
    // Reine Ziffern duerfen Tausenderpunkte ueberspringen: "17977" markiert "17.977"
    var muster = /^\d+$/.test(begriff)
      ? begriff.split("").join("\\.?")
      : begriff.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return roh.replace(new RegExp(muster, "gi"), function (m) { return "<mark>" + m + "</mark>"; });
  }
  function passt(zeile, felder) {
    var suchtext = felder.map(function (f) { return zeile[f]; }).join(" ").toLocaleLowerCase("de-DE");
    var kurz = begriff.toLocaleLowerCase("de-DE");
    return suchtext.indexOf(kurz) >= 0 || suchtext.split(".").join("").indexOf(kurz.split(".").join("")) >= 0;
  }

  // --- Spalten je Ansicht --------------------------------------------------
  var mitMarke = function (c) { return markiere(c.getValue()); };
  var grau = function (c) { return '<span class="gedaempft">' + markiere(c.getValue()) + "</span>"; };
  var warnzeichen = function (c) {
    return c.getValue() ? '<span title="' + escapeHtml(c.getValue()) + '">▲</span>' : "";
  };

  // Wie in der TUI: Tanken (T) und Liter hervorgehoben, die anderen Kuerzel gedaempft
  var kuerzel = function (c) {
    return '<span class="' + (c.getValue() === "T" ? "tankfarbe" : "gedaempft") + '">' + markiere(c.getValue()) + "</span>";
  };
  var liter = function (c) { return '<span class="tankfarbe">' + markiere(c.getValue()) + "</span>"; };

  // cssClass "gf" markiert die Zellen, die bei einer Geschaeftsfahrt gruen werden (wie in der TUI)
  var FAHRTENSPALTEN = [
    { title: "", field: "warnung", width: 32, hozAlign: "center", formatter: warnzeichen },
    { title: "Kat", field: "kat", width: 54, hozAlign: "center", headerHozAlign: "center", formatter: kuerzel },
    { title: "Datum", field: "datum", width: 116, formatter: mitMarke, cssClass: "gf" },
    { title: "Tag", field: "tag", width: 54, formatter: grau },
    { title: "Fahrzeit", field: "zeit", width: 148, formatter: grau },
    { title: "Ziel", field: "ziel", minWidth: 240, formatter: mitMarke, cssClass: "gf" },
    { title: "Reisezweck", field: "zweck", minWidth: 170, formatter: mitMarke, cssClass: "gf" },
    { title: "Liter", field: "liter", width: 86, hozAlign: "right", headerHozAlign: "right", formatter: liter },
    { title: "km Anfang", field: "kmAnfang", width: 112, hozAlign: "right", headerHozAlign: "right", formatter: grau },
    { title: "km Ende", field: "kmEnde", width: 104, hozAlign: "right", headerHozAlign: "right", formatter: grau },
    { title: "geschäftl.", field: "geschaeftlich", width: 118, hozAlign: "right", headerHozAlign: "right", formatter: mitMarke, cssClass: "km-geschaeftlich" },
    { title: "privat", field: "privat", width: 90, hozAlign: "right", headerHozAlign: "right", formatter: mitMarke }
  ];

  var ANSICHTEN = {
    liste: {
      quelle: function () { return "/api/fahrten?jahr=" + jahr + "&monat=" + monat; },
      spalten: FAHRTENSPALTEN,
      suchfelder: ["kat", "datum", "tag", "zeit", "ziel", "zweck", "liter", "kmAnfang", "kmEnde", "geschaeftlich", "privat"],
      leer: "Keine Fahrt passt zur Suche.",
      oeffnen: function (d) { return "/fahrten/" + d.id + "/bearbeiten"; },
      zeile: function (el, d) {
        el.classList.toggle("wt-warn", !!d.warnung);
        el.classList.toggle("geschaeftsfahrt", !d.privatfahrt);
      }
    },
    jahresliste: {
      quelle: function () { return "/api/fahrten?jahr=" + jahr; },
      spalten: FAHRTENSPALTEN,
      suchfelder: ["kat", "datum", "tag", "zeit", "ziel", "zweck", "liter", "kmAnfang", "kmEnde", "geschaeftlich", "privat"],
      leer: "Keine Fahrt passt zur Suche.",
      gruppe: "monat",
      oeffnen: function (d) { return "/fahrten/" + d.id + "/bearbeiten"; },
      zeile: function (el, d) {
        el.classList.toggle("wt-warn", !!d.warnung);
        el.classList.toggle("geschaeftsfahrt", !d.privatfahrt);
      }
    },
    blacklist: {
      quelle: function () { return "/api/blacklist"; },
      spalten: [
        { title: "Datum", field: "datum", width: 130, formatter: mitMarke },
        { title: "Grund", field: "grund", minWidth: 300, formatter: mitMarke },
        { title: "Belege", field: "belege", width: 90, hozAlign: "right", headerHozAlign: "right", formatter: grau }
      ],
      suchfelder: ["datum", "grund"],
      leer: "Kein Sperrtag passt zur Suche.",
      oeffnen: function (d) { return "/blacklist/" + d.id + "/bearbeiten"; }
    },
    tagebuch: {
      quelle: function () { return "/api/tagebuch"; },
      uebersicht: "/tagebuch/uebersicht",
      spalten: [
        { title: "Datum", field: "datum", width: 116, formatter: mitMarke },
        { title: "Tag", field: "tag", width: 54, formatter: grau },
        { title: "Notiz", field: "text", minWidth: 320, formatter: mitMarke },
        { title: "Tacho", field: "km", width: 100, hozAlign: "right", headerHozAlign: "right", formatter: mitMarke },
        { title: "Fahrten", field: "fahrten", width: 90, hozAlign: "right", headerHozAlign: "right", formatter: grau },
        {
          title: "Status", field: "status", width: 110,
          formatter: function (c) {
            return c.getValue() === "offen" ? '<span class="schwere-warning">offen</span>' : grau(c);
          }
        }
      ],
      suchfelder: ["datum", "tag", "text", "km", "status"],
      leer: "Keine Notiz vorhanden oder keine passt zur Suche.",
      oeffnen: function (d) { return "/tagebuch/" + d.id + "/bearbeiten"; }
    },
    adressen: {
      quelle: function () { return "/api/adressen"; },
      spalten: [
        {
          title: "Kategorie", field: "kategorie", width: 150,
          formatter: function (c) {
            var art = String(c.getRow().getData().art || "").replace(/[^a-z_]/g, "");
            return '<span class="adr-etikett adr-' + art + '">' + markiere(c.getValue()) + "</span>";
          }
        },
        { title: "Name", field: "name", minWidth: 220, formatter: function (c) { return '<span class="adr-name">' + markiere(c.getValue()) + "</span>"; } },
        { title: "Adresse", field: "adresse", minWidth: 300, formatter: mitMarke },
        {
          title: "Entfernung", field: "km", width: 110, hozAlign: "right", headerHozAlign: "right",
          formatter: function (c) {
            return c.getValue() ? escapeHtml(c.getValue()) + ' <span class="gedaempft">km</span>' : "";
          }
        },
        {
          title: "Fahrten", field: "fahrten", width: 150,
          formatter: function (c) {
            var n = Number(c.getValue()) || 0;
            if (!n) return '<span class="gedaempft">-</span>';
            var meiste = Number(c.getRow().getData().meiste) || n;
            return '<span class="adr-nutzung"><span class="adr-balken"><span style="width:' + Math.max(6, Math.round(n / meiste * 100)) +
              '%"></span></span><span class="adr-zahl">' + n + "</span></span>";
          }
        }
      ],
      filter: function (zeile) {
        var wahl = document.getElementById("kategoriefilter");
        return !wahl || !wahl.value || zeile.kategorie === wahl.value;
      },
      suchfelder: ["kategorie", "name", "adresse"],
      leer: "Keine Adresse passt zur Suche.",
      oeffnen: function (d) { return "/adressen/" + d.id + "/bearbeiten"; }
    },
    belege: {
      quelle: function () { return "/api/belege?teil=zugeordnet"; },
      spalten: [
        {
          title: "Art", field: "art", width: 100,
          formatter: function (c) {
            return c.getValue() === "offen" ? '<span class="schwere-warning">offen</span>' : grau(c);
          }
        },
        { title: "Datum", field: "datum", width: 116, formatter: mitMarke },
        { title: "Zeit", field: "zeit", width: 72, formatter: grau },
        { title: "Bezug", field: "bezug", minWidth: 280, formatter: mitMarke },
        { title: "Bemerkung", field: "bemerkung", width: 240, hozAlign: "right", headerHozAlign: "right", formatter: mitMarke },
        {
          title: "Datei", field: "datei", minWidth: 220,
          formatter: function (c) {
            var d = c.getRow().getData();
            if (!d.vorhanden) return '<span class="schwere-warning" title="Datei nicht gefunden">▲ ' + markiere(c.getValue()) + "</span>";
            return '<a href="/belege/' + d.id + '/datei" target="_blank" rel="noopener">' + markiere(c.getValue()) + "</a>";
          }
        }
      ],
      suchfelder: ["art", "datum", "bezug", "bemerkung", "datei"],
      leer: "Kein Beleg passt zur Suche.",
      oeffnen: function (d) {
        if (d.art === "offen") return "/belege/" + d.id + "/zuordnen";
        return d.fahrt ? "/fahrten/" + d.fahrt + "/bearbeiten" : null;
      }
    }
  };

  // --- Tabelle -------------------------------------------------------------
  var tabelle = null;
  var konfig = ANSICHTEN[ansicht];
  if (konfig && document.getElementById("tabelle")) {
    var optionen = {
      ajaxURL: konfig.quelle(),
      layout: "fitColumns",
      height: "100%",
      headerSortElement: "",
      columnDefaults: { headerSort: false },
      placeholder: konfig.leer,
      columns: konfig.spalten
    };
    if (konfig.gruppe) {
      optionen.groupBy = konfig.gruppe;
      optionen.groupHeader = function (wert, anzahl) {
        return escapeHtml(wert) + '<span class="gedaempft"> · ' + anzahl + (anzahl === 1 ? " Fahrt" : " Fahrten") + "</span>";
      };
    }
    if (konfig.zeile) {
      optionen.rowFormatter = function (row) { konfig.zeile(row.getElement(), row.getData()); };
    }
    tabelle = new Tabulator("#tabelle", optionen);

    if (konfig.oeffnen) {
      tabelle.on("rowClick", function (e, row) {
        // Ein Klick auf den Dateilink oeffnet die Datei, nicht den Dialog
        if (e.target && e.target.closest("a")) return;
        var ziel = konfig.oeffnen(row.getData());
        if (ziel) htmx.ajax("GET", ziel, { target: "#dialog", swap: "outerHTML" });
      });
    }
  }

  function suchen(wert) {
    begriff = wert.trim();
    if (typeof filterAnwenden === "function") filterAnwenden();
    if (!tabelle) return;
    if (begriff || konfig.filter) {
      tabelle.setFilter(function (zeile) {
        return (!begriff || passt(zeile, konfig.suchfelder)) && (!konfig.filter || konfig.filter(zeile));
      });
    } else {
      tabelle.clearFilter();
    }
    tabelle.redraw(true);
  }
  var eingabe = document.getElementById("suche");
  if (eingabe) {
    eingabe.addEventListener("input", function () { suchen(eingabe.value); });
    eingabe.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { eingabe.value = ""; suchen(""); }
    });
  }

  var kategoriefilter = document.getElementById("kategoriefilter");
  if (kategoriefilter) kategoriefilter.addEventListener("change", function () { suchen(begriff); });

  // --- Dialog --------------------------------------------------------------
  window.schliesseDialog = function () {
    var dialog = document.getElementById("dialog");
    if (dialog) dialog.outerHTML = '<div id="dialog"></div>';
  };
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && document.querySelector(".dialog-hintergrund")) window.schliesseDialog();
    // Strg+S speichert den offenen Dialog, wie in der TUI. Der Knopf kann ueber form="..."
    // ausserhalb seines Formulars stehen, deshalb wird er geklickt statt das Formular gesendet.
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      var speichern = document.querySelector("#dialog button[type=submit].btn-primary");
      if (speichern) { e.preventDefault(); speichern.click(); }
    }
  });
  document.body.addEventListener("click", function (e) {
    if (e.target && e.target.classList.contains("dialog-hintergrund")) window.schliesseDialog();
    // Reiter im Dialog: nur umschalten, der Inhalt liegt schon im Formular
    var reiter = e.target && e.target.closest ? e.target.closest(".dlg-reiter") : null;
    if (!reiter) return;
    var form = reiter.closest("form");
    form.querySelectorAll(".dlg-reiter").forEach(function (r) {
      r.classList.toggle("aktiv", r === reiter);
      r.setAttribute("aria-selected", r === reiter ? "true" : "false");
    });
    form.querySelectorAll(".dlg-seite").forEach(function (s) { s.hidden = s.dataset.seite !== reiter.dataset.reiter; });
    form.querySelector("input[name=reiter]").value = reiter.dataset.reiter;
  });
  // Direkt aufgerufene Einstellungen stehen ueber der Monatsliste. Die Adresse zeigt dann auf
  // die Liste, damit Neuladen und Zurueck nicht wieder im Dialog landen.
  if (location.pathname === "/einstellungen" || location.pathname === "/info") {
    history.replaceState(null, "", "/fahrten?jahr=" + jahr + "&monat=" + monat);
  }

  // Nach jeder Aenderung: Tabelle und Uebersicht neu laden. Serverseitig gezeichnete
  // Ansichten (Kalender, Jahr) holen die ganze Seite, das ist billiger als Teilstuecke.
  function neuLaden() {
    if (!tabelle) { location.reload(); return; }
    tabelle.setData(konfig.quelle()).then(function () { suchen(begriff); });
    if (ansicht === "belege") {
      belegeNeu(null);
      return;
    }
    if (document.getElementById("uebersicht")) {
      var ziel = konfig.uebersicht || "/uebersicht?jahr=" + jahr + (ansicht === "jahresliste" ? "&art=jahr" : "&monat=" + monat);
      htmx.ajax("GET", ziel, { target: "#uebersicht", swap: "outerHTML" });
    }
  }
  document.body.addEventListener("datenGeaendert", neuLaden);

  // Nur Belege geaendert: Tabelle der Belege, Zaehler und Eingang. Hat der Eingang die Aenderung
  // selbst geschickt, bringt er seine Antwort schon mit - sonst verschwaende die Meldung sofort.
  function belegeNeu(quelle) {
    if (ansicht !== "belege") return;
    if (tabelle) tabelle.setData(konfig.quelle()).then(function () { suchen(begriff); });
    htmx.ajax("GET", "/belege/uebersicht", { target: "#uebersicht", swap: "outerHTML" });
    var eingang = document.getElementById("eingang");
    if (eingang && !(quelle && quelle.closest && quelle.closest("#eingang"))) {
      htmx.ajax("GET", "/belege/eingang", { target: "#eingang", swap: "outerHTML" });
    }
  }
  document.body.addEventListener("belegeGeaendert", function (e) { belegeNeu(e.target); });

  // --- Belegeingang: Auswahl und Filter -----------------------------------
  // Die Vorschau rechts laedt htmx, hier wird nur die gewaehlte Zeile markiert. Der Filter
  // blendet Zeilen im Browser aus und bleibt stehen, wenn der Eingang neu gezeichnet wird.
  var belegfilter = "";
  function filterAnwenden() {
    document.querySelectorAll(".filterknopf").forEach(function (k) {
      k.classList.toggle("aktiv", (k.dataset.filter || "") === belegfilter);
    });
    var suchtext = (begriff || "").toLowerCase();
    document.querySelectorAll(".eingang-zeile").forEach(function (z) {
      z.hidden = (belegfilter !== "" && z.dataset.ordner !== belegfilter) ||
        (suchtext !== "" && z.textContent.toLowerCase().indexOf(suchtext) < 0);
    });
  }

  // --- Fahrtdialog: Ziel aus dem Adressbuch -------------------------------
  // Wie in der TUI: Ziel, Kategorie und Zweck vorschlagen, die km aus der einfachen Entfernung,
  // bei Hin- und Rueckfahrt doppelt. Ein leerer Zweck bekommt den Vorschlag, ein getippter bleibt.
  function kmAusAdressbuch(form) {
    var wahl = form.querySelector("#f-adressbuch");
    var opt = wahl && wahl.selectedOptions[0];
    if (!opt || !opt.dataset.km || Number(opt.dataset.km) <= 0) return;
    var hin = form.querySelector("input[name=hin_und_zurueck]");
    var km = Math.round(Number(opt.dataset.km) * (hin && hin.checked ? 2 : 1));
    var kat = form.querySelector("#f-kategorie");
    var gesch = kat && kat.selectedOptions[0] && kat.selectedOptions[0].dataset.geschaeftlich === "1";
    form.querySelector("#f-km_geschaeftlich").value = gesch ? km : 0;
    form.querySelector("#f-km_privat").value = gesch ? 0 : km;
  }
  document.body.addEventListener("change", function (e) {
    var ziel = e.target;
    if (!ziel || !ziel.closest) return;
    var form = ziel.closest("form");
    if (!form) return;
    if (ziel.id === "f-adressbuch") {
      var opt = ziel.selectedOptions[0];
      if (!opt || !opt.value) return;
      form.querySelector("#f-ziel").value = opt.dataset.ziel || "";
      var kat = form.querySelector("#f-kategorie");
      if (kat && opt.dataset.kategorie && kat.querySelector('option[value="' + opt.dataset.kategorie + '"]')) kat.value = opt.dataset.kategorie;
      var zweck = form.querySelector("#f-zweck");
      if (zweck && !zweck.value && opt.dataset.zweck) zweck.value = opt.dataset.zweck;
      kmAusAdressbuch(form);
    } else if (ziel.id === "f-kategorie" || ziel.name === "hin_und_zurueck") {
      kmAusAdressbuch(form);
    }
  });

  // --- Belege: Unterreiter "Offen" und "Zugeordnet" ------------------------
  // Beide Teile liegen in der Seite, umgeschaltet wird nur die Sichtbarkeit. Die Tabelle muss
  // danach neu zeichnen, im versteckten Teil hatte sie keine Hoehe.
  document.body.addEventListener("click", function (e) {
    var reiter = e.target && e.target.closest ? e.target.closest(".unterreiter") : null;
    if (!reiter) return;
    e.preventDefault();
    var teil = reiter.dataset.teil;
    document.querySelectorAll(".unterreiter").forEach(function (r) { r.classList.toggle("aktiv", r === reiter); });
    document.querySelectorAll(".belegteil").forEach(function (b) { b.hidden = b.id !== "teil-" + teil; });
    history.replaceState(null, "", "/belege?teil=" + teil);
    if (tabelle && teil === "zugeordnet") tabelle.redraw(true);
  });
  document.body.addEventListener("click", function (e) {
    var ziel = e.target && e.target.closest ? e.target : null;
    if (!ziel) return;
    var knopf = ziel.closest(".filterknopf");
    if (knopf) {
      belegfilter = knopf.dataset.filter || "";
      filterAnwenden();
      var erste = document.querySelector(".eingang-zeile:not([hidden])");
      if (erste && !erste.classList.contains("aktiv")) erste.click();
      return;
    }
    var zeile = ziel.closest(".eingang-zeile");
    if (zeile) {
      document.querySelectorAll(".eingang-zeile.aktiv").forEach(function (z) { z.classList.remove("aktiv"); });
      zeile.classList.add("aktiv");
    }
  });
  document.body.addEventListener("htmx:afterSwap", function (e) {
    if (e.target && e.target.id === "eingang" && (belegfilter || begriff)) filterAnwenden();
  });

  // --- Belege ablegen ------------------------------------------------------
  // Dateien auf das Feld ziehen: der Browser gibt sie dem Dateifeld, das Formular schickt ab.
  function istDateiZug(e) {
    return e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types || [], "Files") >= 0;
  }
  document.addEventListener("dragover", function (e) {
    if (!istDateiZug(e)) return;
    var feld = e.target.closest && e.target.closest("[data-ablage]");
    // Ausserhalb eines Feldes nicht ablegen lassen, sonst oeffnet der Browser die Datei selbst
    e.preventDefault();
    e.dataTransfer.dropEffect = feld ? "copy" : "none";
    document.querySelectorAll("[data-ablage]").forEach(function (f) { f.classList.toggle("ueber", f === feld); });
  });
  document.addEventListener("dragleave", function (e) {
    if (e.target === document.documentElement || !e.relatedTarget) {
      document.querySelectorAll("[data-ablage].ueber").forEach(function (f) { f.classList.remove("ueber"); });
    }
  });
  document.addEventListener("drop", function (e) {
    if (!istDateiZug(e)) return;
    e.preventDefault();
    document.querySelectorAll("[data-ablage].ueber").forEach(function (f) { f.classList.remove("ueber"); });
    var feld = e.target.closest && e.target.closest("[data-ablage]");
    if (!feld || !e.dataTransfer.files.length) return;
    var eingabe = feld.querySelector("input[type=file]");
    eingabe.files = e.dataTransfer.files;
    feld.requestSubmit();
  });

  // Der zuletzt gewaehlte Ablageordner bleibt stehen, auch nach dem Neuzeichnen des Eingangs
  function ordnerMerken() {
    var wahl = document.querySelector("#eingang select[name=ordner]");
    if (!wahl) return;
    try {
      var gespeichert = localStorage.getItem("christo-ablageordner");
      if (gespeichert && wahl.querySelector('option[value="' + gespeichert + '"]')) wahl.value = gespeichert;
    } catch (e) { /* ohne Speicher weiter */ }
    wahl.addEventListener("change", function () {
      try { localStorage.setItem("christo-ablageordner", wahl.value); } catch (e) { /* ohne Speicher weiter */ }
    });
  }
  ordnerMerken();
  document.body.addEventListener("htmx:afterSwap", function (e) {
    if (e.target && e.target.id === "eingang") ordnerMerken();
  });

  // --- Abgleich mit der TUI ------------------------------------------------
  // Der Server meldet einen Stand, der steigt, sobald jemand anderes schreibt. Steht ein Dialog
  // offen, wartet das Neuladen, bis er zu ist - sonst verschwaende die Eingabe.
  var bekannterStand = null;
  var ausstehend = false;
  function standHolen(nurMerken) {
    if (document.hidden) return;
    fetch("/api/stand", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d) return;
        var geaendert = bekannterStand !== null && d.stand !== bekannterStand;
        bekannterStand = d.stand;
        if (geaendert && !nurMerken) ausstehend = true;
        if (ausstehend && !document.querySelector(".dialog-hintergrund")) {
          ausstehend = false;
          neuLaden();
        }
      })
      .catch(function () { /* Server weg: beim naechsten Mal wieder */ });
  }
  // Notiz gespeichert und gleich weiter zur Fahrt: erst neu laden, wenn der Dialog zu ist
  document.body.addEventListener("notizGeaendert", function () { ausstehend = true; });
  standHolen(true);
  setInterval(function () { standHolen(false); }, 2500);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) standHolen(false); });
  // Eigene Aenderungen laden ohnehin neu - danach nur den Stand mitnehmen
  document.body.addEventListener("htmx:afterRequest", function (e) {
    var methode = e.detail && e.detail.requestConfig && e.detail.requestConfig.verb;
    if (methode && methode.toLowerCase() === "post") standHolen(true);
  });
})();
