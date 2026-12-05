import { chromium } from "playwright-core";
import { pathToFileURL } from "node:url";
import path from "node:path";
const dateien = process.argv.slice(2);
const browser = await chromium.launch({ executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", headless: true });
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
const fehler = [];
page.on("console", (m) => { if (m.type() === "error") fehler.push(m.text()); });
page.on("pageerror", (e) => fehler.push(String(e)));
page.on("requestfailed", (r) => fehler.push(`FAILED ${r.url()}`));
for (const d of dateien) {
  const [datei, hash] = d.split("#");
  await page.goto("about:blank");
  await page.goto(pathToFileURL(path.resolve(datei)).href + (hash ? `#${hash}` : ""));
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(400);
  const fonts = await page.evaluate(() => [...document.fonts].filter(f => f.status === "loaded").map(f => `${f.family} ${f.weight}`));
  await page.screenshot({ path: datei.replace(".html", hash ? `-${hash}.png` : ".png") });
  console.log(d, "fonts:", [...new Set(fonts)].join(", "));
}
console.log("Fehler:", fehler.length ? fehler.join("\n") : "keine");
await browser.close();
