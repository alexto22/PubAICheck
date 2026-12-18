// Optional release tooling. Run with Playwright and a local Chromium browser.
const { chromium } = require("playwright");
const { pathToFileURL } = require("node:url");
const path = require("node:path");
const fs = require("node:fs");

(async () => {
  const [, , html, out] = process.argv;
  if (!html || !out) throw Error("Usage: node benchmarks/export.cjs matrix.html NEW_DIR");
  fs.mkdirSync(out);
  const browser = await chromium.launch({executablePath: process.env.CHROME_PATH});
  try {
    const page = await browser.newPage({deviceScaleFactor: 2});
    await page.goto(pathToFileURL(path.resolve(html)).href);
    const width = Number(await page.locator("body").getAttribute("data-width"));
    await page.setViewportSize({width, height: 1000});
    await page.evaluate(() => document.fonts.ready);
    for (const name of ["workbooks", "recovery", "controls", "external"]) {
      const section = page.locator("section#" + name);
      const overflow = await section.evaluate(el => [el, ...el.querySelectorAll("th,td")]
        .some(cell => cell.scrollWidth > cell.clientWidth));
      if (overflow) throw Error("Text overflow in " + name);
      await section.screenshot({path: path.join(out, name + ".png")});
    }
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
