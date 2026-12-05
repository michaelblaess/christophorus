# Web-Muster aus christo.web

Was sich beim Bau der Weboberfläche von Christophorus bewährt hat, aufgeschrieben für die
Übernahme in andere Webprojekte (Anlass war RDE.Web mit ASP.NET Core MVC, Bootstrap 5 und
Tabulator). Die Muster sind absichtlich ohne FastHTML-Wissen lesbar: was hier "Route" heißt,
ist dort ein Controller, was "Fragment" heißt, ein PartialView.

Stand 17.09.2026, alles am laufenden Programm geprüft.

## 1. Ein Reiter ist eine eigene Adresse

Die sieben Reiter (Monatsliste, Jahresliste, Kalender, Jahr, Blacklist, Belege, Arbeitszeit)
sind keine Zustände im Browser, sondern sieben Adressen. Das kostet einen Seitenaufbau beim
Wechsel und spart alles andere: Der Link ist teilbar, der Zurück-Knopf funktioniert, ein
Neuladen landet wieder an derselben Stelle, und kein Reiter hält heimlich veraltete Daten.

Der Zeitraum steht im Abfrageteil (`?jahr=2026&monat=5`), nicht in der Sitzung. Die
Pfeilnavigation ist damit ein gewöhnlicher Link.

## 2. Tabellen kommen als Daten, nicht als HTML

Jede Tabelle ist ein leeres `<div>`, das Tabulator aus einer JSON-Route füllt
(`/api/fahrten`, `/api/blacklist`, `/api/belege`). Vorteile im Alltag:

- Nach einer Änderung lädt nur die Tabelle neu, nicht die Seite.
- Die Suche filtert ohne Serveranfrage über die schon geladenen Zeilen.
- Die Formatierung (Tausenderpunkt, deutsches Datum) entsteht **serverseitig** und liegt
  fertig in der Zeile. Der Browser formatiert nichts nach, also gibt es auch keine zweite
  Wahrheit über das Zahlenformat.

Die Zeile trägt zusätzlich Merkmale für die Darstellung (`privatfahrt`, `warnung`), aus denen
der `rowFormatter` die Klassen setzt. Fachlogik bleibt damit auf dem Server.

## 3. Dialoge sind Serverfragmente, Fehler stehen am Feld

Ein Klick auf eine Zeile holt den Bearbeiten-Dialog als HTML-Stück und hängt es in ein
festes `<div id="dialog">`. Abschicken geht an dieselbe Route zurück:

- **Alles in Ordnung:** Antwort ist ein leerer Dialog plus ein Ereignis im Kopf
  (`HX-Trigger: datenGeaendert`). Der Dialog verschwindet, die Tabelle lädt neu.
- **Eingabefehler:** Antwort ist derselbe Dialog mit den eingegebenen Werten und einem
  Fehlertext je Feld. Kein Datenverlust, keine Fehlerliste oben ohne Bezug.

Geprüft wird ausschließlich auf dem Server. Eine zweite Prüfung im Browser wäre eine zweite
Stelle, an der die Regeln stehen, und die beiden laufen früher oder später auseinander.

## 4. Ein Ereignis für alle Änderungen

Statt `fahrtGespeichert`, `fahrtGeloescht`, `sperrtagGespeichert` gibt es genau ein Ereignis
`datenGeaendert`. Der Browser hört einmal darauf und lädt Tabelle und Kennzahlen neu. Die
serverseitig gezeichneten Ansichten (Kalender, Jahr) haben keine Tabelle und laden die ganze
Seite - das ist billiger als Teilaktualisierungen für Ansichten, die man selten ändert.

## 5. Suche, die deutsche Zahlen versteht

Das Suchfeld filtert über alle sichtbaren Spalten. Zwei Kleinigkeiten machen den Unterschied:

- Eine reine Ziffernfolge darf Tausenderpunkte überspringen: `17977` findet `17.977`.
- Der Treffer wird im Text markiert (`<mark>`), nicht nur die Zeile gezeigt.

`Esc` leert das Feld. Die Kennzahlen unter der Tabelle rechnen weiter über den ganzen
Zeitraum, nicht über die Treffer - sonst sieht man eine Monatssumme, die es nicht gibt.

## 6. Themes als CSS-Variablen, eine einzige Stilebene

Alle Farben kommen aus Variablen (`--wt-bg-primary`, `--wt-accent-fill`, `--wt-red` und so
weiter), die das Hilfsprojekt web-themes erzeugt. Kein einziger Farbwert steht im eigenen
Stylesheet. Das Umschalten setzt ein Attribut am `<html>`-Element, mehr nicht.

Wichtig für Bootstrap-Projekte: Tabler belegt `data-theme` selbst. Das eigene Theme braucht
deshalb ein eigenes Attribut (`data-web-theme`), und `data-bs-theme` wird zusätzlich auf hell
oder dunkel gesetzt, damit die Bausteine von Bootstrap mitziehen.

## 7. Namen können mit dem Framework kollidieren

Die Kalenderfelder hießen zuerst `.tag`. Tabler hat unter demselben Namen eine
Badge-Komponente mit `display: inline-flex`, also liefen die Einträge im Tagesfeld
nebeneinander statt untereinander. Das Fehlerbild sah nach einem Layoutfehler aus, nicht nach
einer Namenskollision.

Gegenmittel: eigene Klassennamen vor dem Einbau gegen das Framework-Stylesheet prüfen, und
im Zweifel ein Präfix nehmen (`kalendertag-*`). Ein kurzer `grep` über die Vendor-CSS-Datei
findet das in Sekunden.

## 8. Downloads über ein Formular, nicht über einen Link

Der Export ist eine Auswahl (Excel, JSON, Markdown) plus Knopf in einem `<form method="get">`.
Der Browser lädt die Datei herunter und lässt die Seite stehen. Die Datei entsteht in einem
temporären Verzeichnis und geht als Antwort mit
`Content-Disposition: attachment; filename*=UTF-8''...` raus - der Stern und die Kodierung
sind nötig, sobald Umlaute im Dateinamen stehen.

## 9. Deutsche Formate rein wie raus

Eingabe und Ausgabe sprechen dieselbe Sprache: Datum `TT.MM.JJJJ`, Kilometer mit
Tausenderpunkt, Liter mit Komma. Die Umrechnung steht an genau einer Stelle
(`services/formatting.py`) und wird von Oberfläche, Web und Tests gemeinsam benutzt.

Beim Lesen wird großzügig geparst (`1.500` und `1500` und `1 500`), beim Schreiben streng
formatiert. Fehlertexte sagen, was zu tun ist ("Datum bitte als TT.MM.JJJJ eintragen, zum
Beispiel 16.05.2026"), nicht, was falsch war.

## 10. Vorgabewerte müssen zu denen passen, die der Kern liest

Die Einstellungsmaske las einen Schalter mit dem Vorgabewert "aus", während die
Plausibilitätsprüfung denselben Schlüssel mit "an" liest. Ergebnis: Die Maske zeigte einen
leeren Haken, und das erste Speichern hätte die Toleranz unbemerkt abgeschaltet.

Die Vorgabewerte gehören deshalb neben den Schalter geschrieben und werden von einem Test
gegen die Werte des Kerns gehalten. Das ist kein Sonderfall dieser Anwendung: Überall, wo
eine Maske Einstellungen mit Standardwerten anzeigt, ist das die stillste Fehlerquelle.

## 11. Zwei Oberflächen auf einer Datenbank

Bis zum 17.10.2026 arbeitete die Weboberfläche auf einer Kopie. Seitdem greift sie direkt auf
die Datenbank zu, gleichzeitig mit der TUI. Die Kopie gibt es weiter als Option.

- **Sperren sind bei zwei Prozessen auf einem Rechner kein Thema**, solange beide einen
  Busy-Timeout setzen. Gemessen: 60 Schreibvorgänge über HTTP und 60 direkt, parallel, kamen
  alle an, ohne einen Sperrfehler. Der Abgleich durch Dropbox ist damit nicht geprüft.
- **Die andere Seite muss erfahren, dass sich etwas geändert hat.** SQLite liefert dafür
  `PRAGMA data_version`. Der Wert steigt je Verbindung, sobald eine *andere* Verbindung
  schreibt. Eigene Schreibvorgänge zählen nicht mit, ein doppeltes Neuladen gibt es also nicht.
  Die TUI fragt alle zwei Sekunden, der Browser fragt `/api/stand`.
- **Neuladen wartet, solange ein Dialog offen ist.** Sonst passt die Liste dahinter nicht mehr
  zu dem, was der Dialog beim Speichern annimmt, oder die Eingabe verschwindet.
- In .NET mit SQL Server wäre das Gegenstück `rowversion` oder ein Änderungszähler je Tabelle.
  Die Regel bleibt dieselbe: die Oberfläche fragt einen billigen Zähler, nicht die Daten.

## 12. Hochladen mit HTMX: das Ziel ausdrücklich angeben

Ein Formular mit `hx-swap="outerHTML"` ersetzt ohne `hx-target` **sich selbst** mit der
Antwort. Schickt der Server den ganzen Bereich zurück, in dem das Formular steht, steckt danach
der Bereich in sich selbst: doppelte Überschrift, alte Texte darunter. Die Tests sehen das nicht,
die Antwort ist richtig, nur der Ort ist falsch. Aufgefallen ist es erst im Screenshot.

Zwei weitere Punkte vom selben Tag:

- **Formulare lassen sich nicht verschachteln.** Der Fahrtdialog hat ein eigenes Formular für
  Belege. Der Knopf "Speichern" steht deshalb außerhalb des Fahrtformulars und verweist mit
  `form="<id>"` darauf.
- **Ziehen und Ablegen braucht wenig Code:** beim `drop` die Dateien ins Dateifeld schreiben
  (`input.files = e.dataTransfer.files`) und `requestSubmit()` rufen, dann läuft derselbe Weg wie
  beim Klicken. Außerhalb des Feldes `dragover` abfangen, sonst öffnet der Browser die Datei.

## 13. Was sich im Browser beweisen lässt, nicht behaupten

Zu jedem Reiter gehört ein Durchlauf im echten Browser (playwright-core mit Edge headless),
der klickt, speichert, löscht und dabei Konsolenfehler sowie externe Anfragen mitschreibt.
Zwei Dinge hat erst dieser Durchlauf gezeigt: die Namenskollision aus Punkt 7 und ein
`<details>`-Block ohne `<summary>`, der im Browser das Wort "Details" statt der eigenen
Beschriftung anzeigte. Beides war in den Tests unsichtbar, weil beides korrektes HTML ist.
