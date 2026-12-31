import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const htmlPath = path.join(__dirname, "cards.html");
const outputDir = path.join(__dirname, "cards_export");

const names = [
  "01-cover.png",
  "02-not-assets.png",
  "03-audience.png",
  "04-contents.png",
  "05-routes.png",
  "06-maintain.png",
  "07-boundary.png",
  "08-cta.png",
];

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 1600 }, deviceScaleFactor: 1 });
await page.goto(`file://${htmlPath.replace(/\\/g, "/")}`);
await page.evaluate(() => document.fonts.ready);

for (let i = 1; i <= 8; i += 1) {
  const card = page.locator(`#card-${i}`);
  await card.screenshot({ path: path.join(outputDir, names[i - 1]) });
}

await browser.close();
console.log(`Exported ${names.length} cards to ${outputDir}`);
