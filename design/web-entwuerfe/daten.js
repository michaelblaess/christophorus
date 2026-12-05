// Demodaten aus docs/screenshots/de/01-month-list.png (anonymisiert, Mai 2026)
const FAHRZEUG = {
  name: "Kompaktkombi", kennzeichen: "XX-CH 26", vertrag: "V-2026-001",
  leasingVon: "01.01.2026", leasingBis: "31.12.2028", kmMonat: 1500,
  kmStart: 12000, kmEnde: 66000, kmAktuell: 18700,
};

const ROH = [
  ["04.05.2026","Mo","07:15","10:40","Steuerbüro Musterweg","Unterlagen abgeben",17417,17441,"g"],
  ["05.05.2026","Di","08:15","11:40","Werkstatt Industriestraße","Inspektion",17441,17458,"g"],
  ["06.05.2026","Mi","09:15","12:40","Kunde Süd, Beispielhausen","Schulung",17458,17543,"g"],
  ["07.05.2026","Do","07:15","10:40","Kunde Nord, Musterstadt","Projektbesprechung",17543,17587,"g"],
  ["07.05.2026","Do","17:05","17:20","Tankstelle Hauptstraße","Tanken",17587,17590,"g"],
  ["08.05.2026","Fr","08:15","11:40","Beispiel AG, Beispielstadt","Kundentermin",17590,17661,"g"],
  ["09.05.2026","Sa","10:00","12:30","Badesee","Ausflug",17661,17709,"p"],
  ["11.05.2026","Mo","08:15","11:40","Werkstatt Industriestraße","Inspektion",17709,17718,"g"],
  ["12.05.2026","Di","09:15","12:40","Kunde Süd, Beispielhausen","Schulung",17718,17805,"g"],
  ["13.05.2026","Mi","07:15","10:40","Kunde Nord, Musterstadt","Projektbesprechung",17805,17851,"g"],
  ["15.05.2026","Fr","09:15","12:40","Musterfirma GmbH, Musterhausen","Abnahme vor Ort",17851,17977,"g"],
  ["16.05.2026","Sa","08:00","18:00","Kunde Nord, Musterstadt","Messeaufbau",17977,18061,"g","Geschäftliche Fahrt am Wochenende"],
  ["18.05.2026","Mo","09:15","12:40","Kunde Süd, Beispielhausen","Schulung",18061,18150,"g"],
  ["19.05.2026","Di","07:15","10:40","Kunde Nord, Musterstadt","Projektbesprechung",18150,18198,"g"],
  ["19.05.2026","Di","17:05","17:20","Tankstelle Hauptstraße","Tanken",18198,18201,"g"],
  ["20.05.2026","Mi","08:15","11:40","Beispiel AG, Beispielstadt","Kundentermin",18201,18276,"g"],
  ["21.05.2026","Do","09:15","12:40","Musterfirma GmbH, Musterhausen","Abnahme vor Ort",18276,18394,"g"],
  ["22.05.2026","Fr","07:15","10:40","Steuerbüro Musterweg","Unterlagen abgeben",18394,18414,"g"],
  ["23.05.2026","Sa","10:00","12:30","Freunde, Musterdorf","Besuch",18414,18476,"p"],
  ["26.05.2026","Di","08:15","11:40","Beispiel AG, Beispielstadt","Kundentermin",18476,18543,"g"],
  ["27.05.2026","Mi","09:15","12:40","Musterfirma GmbH, Musterhausen","Abnahme vor Ort",18543,18663,"g"],
  ["28.05.2026","Do","07:15","10:40","Steuerbüro Musterweg","Unterlagen abgeben",18663,18685,"g"],
  ["29.05.2026","Fr","08:15","11:40","Werkstatt Industriestraße","Inspektion",18685,18700,"g"],
];

const FAHRTEN = ROH.map((r, i) => ({
  id: i + 1, datum: r[0], tag: r[1], zeit: `${r[2]} - ${r[3]}`, ziel: r[4], zweck: r[5],
  kmAnfang: r[6], kmEnde: r[7],
  geschaeftlich: r[8] === "g" ? r[7] - r[6] : null,
  privat: r[8] === "p" ? r[7] - r[6] : null,
  warnung: r[9] || null,
}));

const DE = new Intl.NumberFormat("de-DE");
const fmt = (n) => (n == null ? "" : DE.format(n));
const SUMME = FAHRTEN.reduce((s, f) => {
  s.gesamt += f.kmEnde - f.kmAnfang;
  s.geschaeftlich += f.geschaeftlich || 0;
  s.privat += f.privat || 0;
  return s;
}, { gesamt: 0, geschaeftlich: 0, privat: 0 });
