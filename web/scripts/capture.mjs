#!/usr/bin/env node
/* Capture the studio screenshots against a warmed local backend.
 *
 * Usage:
 *   1. terminal A: uvicorn api.main:app --port 8000   (repo root)
 *   2. terminal B: cd web && npm run dev
 *   3. terminal C: cd web && CHROME_PATH=/path/to/chrome npm run shots
 *
 * A real Chrome/Chromium is required; this repo does not download one.
 * Opens the studio, waits for every skeleton to resolve, starts the replay so the
 * feed is populated, then writes four PNGs into docs/screenshots/.
 */
import { existsSync } from 'node:fs';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';

const here = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.resolve(process.env.SHOT_DIR || path.join(here, '..', '..', 'docs', 'screenshots'));
const BASE = process.env.STUDIO_URL || 'http://127.0.0.1:3000';
const CANDIDATES = [
  process.env.CHROME_PATH,
  '/usr/bin/google-chrome',
  '/usr/bin/google-chrome-stable',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/snap/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
].filter(Boolean);
const executablePath = CANDIDATES.find((candidate) => existsSync(candidate));

if (!executablePath) {
  console.error('[shots] No Chrome/Chromium found. Install one or set CHROME_PATH.');
  process.exit(1);
}

await mkdir(OUT, { recursive: true });
const browser = await puppeteer.launch({
  executablePath,
  headless: true,
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--hide-scrollbars', '--force-device-scale-factor=1'],
});
const page = await browser.newPage();
await page.setViewport({ width: 1600, height: 1000, deviceScaleFactor: 1 });

console.log(`[shots] opening ${BASE}`);
await page.goto(BASE, { waitUntil: 'networkidle0', timeout: 240000 });

// Wait for the real payloads: no skeleton blocks left, and at least one tower row.
await page.waitForFunction(() => document.querySelectorAll('.st-skel').length === 0, { timeout: 240000 }).catch(() => {
  console.warn('[shots] warning: skeletons still present after 4 minutes (cold backend?)');
});
await page.waitForFunction(() => document.querySelectorAll('.st-tower tbody tr').length > 0, { timeout: 60000 })
  .catch(() => console.warn('[shots] warning: no timing-tower rows; the backend returned no laps'));

// Start the replay so the replay card shows frames instead of the idle state.
const startReplay = await page.$('button.st-btn[data-primary="true"]');
if (startReplay) {
  await startReplay.click();
  await new Promise((resolve) => setTimeout(resolve, 7000));
}

const shot = async (target, file) => {
  const element = typeof target === 'string' ? await page.$(target) : null;
  if (typeof target === 'string' && !element) {
    console.warn(`[shots] skipping ${file}: ${target} not found`);
    return;
  }
  if (element) await element.screenshot({ path: path.join(OUT, file) });
  else await page.screenshot({ path: path.join(OUT, file), fullPage: true });
  console.log(`[shots] wrote ${file}`);
};

await shot('page', 'studio-overview-1600.png');
await shot('[data-shot="hero"]', 'studio-telemetry-residual-1600.png');
await shot('#st-tower-card', 'studio-tower-1600.png');
await shot('.st-col-rail', 'studio-gantt-track-1600.png');

await browser.close();
console.log(`[shots] done → ${OUT}`);
