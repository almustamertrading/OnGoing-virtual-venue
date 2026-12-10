// Renders index.html to a PDF and per-slide PNG previews.
// Usage: node build.js [outDir]
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const here = __dirname;
  const out = process.argv[2] || here;
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto('file://' + path.join(here, 'index.html'));
  await page.evaluate(() => document.fonts.ready);
  await page.pdf({ path: path.join(here, 'SixSeven_Mini_Golf_Challenge.pdf'), width: '1280px', height: '720px', printBackground: true, preferCSSPageSize: true });
  const slides = await page.$$('.slide');
  for (let i = 0; i < slides.length; i++) await slides[i].screenshot({ path: path.join(out, `slide-${i + 1}.png`) });
  await browser.close();
  console.log(`rendered ${slides.length} slides`);
})();
