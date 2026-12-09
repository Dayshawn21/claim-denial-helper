// Records the silent, captioned walkthrough video of the public replay.
//
// Start the replay build first (CDH_REPLAY=1, then `npm run build` and
// `npm run start`), then run `npm --prefix frontend run record-walkthrough`.
// It plays the shot list in lib/walkthrough.mjs in headless Chromium and writes
// var/walkthrough-video/walkthrough.webm at the repo root, then walkthrough.mp4
// next to it for GitHub, which does not take WebM. Captions are drawn by
// this script only; the app's pages are not changed.

import { mkdir, readdir, readFile, rename, rm, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "playwright";

import { SHOTS } from "../lib/walkthrough.mjs";

const FRONTEND = join(dirname(fileURLToPath(import.meta.url)), "..");
const OUT_DIR = join(FRONTEND, "..", "var", "walkthrough-video");
const OUT_FILE = join(OUT_DIR, "walkthrough.webm");
// GitHub attachments take MP4, not WebM, so the WebM is re-encoded in the browser.
const MP4_FILE = join(OUT_DIR, "walkthrough.mp4");
const KEEP = new Set(["walkthrough.webm", "walkthrough.mp4"]);
const SIZE = { width: 1280, height: 720 };
const MAX_SECONDS = 60;

class Stop extends Error {
  constructor(message, { keepVideo = false } = {}) {
    super(message);
    this.keepVideo = keepVideo;
  }
}

function baseUrl() {
  const raw = process.env.CDH_WALKTHROUGH_URL || "http://localhost:3000";
  let url;
  try {
    url = new URL(raw);
  } catch {
    throw new Stop(`CDH_WALKTHROUGH_URL is not a URL: ${raw}`);
  }
  if (!["localhost", "127.0.0.1"].includes(url.hostname)) {
    throw new Stop(`Refusing to record ${url.origin}: only localhost or 127.0.0.1.`);
  }
  return url.origin;
}

async function checkServer(base) {
  try {
    const res = await fetch(base, { signal: AbortSignal.timeout(5000) });
    if (!res.ok) throw new Stop(`${base} answered ${res.status}.`);
  } catch (err) {
    if (err instanceof Stop) throw err;
    throw new Stop(`${base} is not answering. Start the replay build first (CDH_REPLAY=1, build, start).`);
  }
}

// The newest saved run of each dev case, by timestamp, from the committed replay.
async function devRunPaths() {
  const replay = JSON.parse(await readFile(join(FRONTEND, "data", "replay.json"), "utf8"));
  const paths = {};
  for (const caseId of ["DEV-A", "DEV-B"]) {
    const runs = replay.runs.filter((r) => r.case_id === caseId);
    if (runs.length === 0) throw new Stop(`No saved ${caseId} run in data/replay.json.`);
    const newest = runs.reduce((a, b) => (Date.parse(b.ts) > Date.parse(a.ts) ? b : a));
    paths[`/runs/:${caseId}`] = `/runs/${newest.id}`;
  }
  return paths;
}

async function setCaption(page, text) {
  await page.evaluate((caption) => {
    let bar = document.getElementById("walkthrough-caption");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "walkthrough-caption";
      Object.assign(bar.style, {
        position: "fixed",
        left: "0",
        right: "0",
        bottom: "0",
        zIndex: "2147483647",
        padding: "18px 48px",
        background: "rgba(16, 16, 16, 0.88)",
        color: "#fff",
        font: "500 22px/1.4 system-ui, sans-serif",
        textAlign: "center",
      });
      document.body.appendChild(bar);
    }
    bar.textContent = caption;
  }, text);
}

async function centre(locator) {
  await locator.evaluate((el) => el.scrollIntoView({ behavior: "smooth", block: "center" }));
}

async function act(page, shot) {
  if (shot.action === "scroll") {
    const heading = page.getByRole("heading", { name: shot.target, exact: true }).first();
    await heading.waitFor({ timeout: 5000 });
    await centre(heading);
  } else if (shot.action === "clickEvidence") {
    const escaped = shot.target.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const button = page.getByRole("button", { name: new RegExp(`^${escaped}(\\s|$)`) }).first();
    await button.waitFor({ timeout: 5000 });
    await centre(button);
    await page.waitForTimeout(600);
    if ((await button.getAttribute("aria-expanded")) !== "true") await button.click();
    await page.waitForTimeout(300);
    await centre(button);
  }
}

// The saved file's real length. Playwright's WebM has no duration header, so
// seek far past the end and read the duration the browser settles on.
async function videoSeconds(browser, file) {
  const page = await browser.newPage();
  try {
    await page.goto(pathToFileURL(file).href);
    return await page.evaluate(
      () =>
        new Promise((resolve, reject) => {
          const v = document.querySelector("video");
          if (!v) return reject(new Error("no video element"));
          const done = () => (Number.isFinite(v.duration) ? resolve(v.duration) : null);
          v.addEventListener("durationchange", done);
          v.addEventListener("loadedmetadata", () => {
            if (!Number.isFinite(v.duration)) v.currentTime = 1e9;
            else done();
          });
          if (v.readyState >= 1) v.dispatchEvent(new Event("loadedmetadata"));
          setTimeout(() => reject(new Error("could not read the video length")), 15000);
        }),
    );
  } finally {
    await page.close();
  }
}

// Plays the WebM in the same Chromium at normal speed and records it again with
// MediaRecorder as H.264 MP4. Takes as long as the video runs. No extra tools.
// The page and the file are served on one made-up origin through request
// routing: a file:// video is cross-origin to its own page, and Chromium refuses
// to capture it.
const CONVERT_ORIGIN = "http://walkthrough.invalid";

async function toMp4(browser, webm, seconds) {
  const page = await browser.newPage();
  try {
    const body = await readFile(webm);
    await page.route(`${CONVERT_ORIGIN}/**`, (route) =>
      route.request().url().endsWith(".webm")
        ? route.fulfill({ body, contentType: "video/webm" })
        : route.fulfill({ body: "<!doctype html><body></body>", contentType: "text/html" }),
    );
    await page.goto(`${CONVERT_ORIGIN}/`);
    const dataUrl = await page.evaluate(
      (limitMs) =>
        new Promise((resolve, reject) => {
          const type = "video/mp4;codecs=avc1.640028";
          if (!MediaRecorder.isTypeSupported(type)) return reject(new Error("this Chromium cannot record MP4"));
          const v = document.createElement("video");
          v.muted = true;
          v.src = "/walkthrough.webm";
          document.body.appendChild(v);
          setTimeout(() => reject(new Error("MP4 re-encoding timed out")), limitMs);
          v.addEventListener(
            "playing",
            () => {
              try {
                const rec = new MediaRecorder(v.captureStream(), { mimeType: type, videoBitsPerSecond: 4_000_000 });
                const chunks = [];
                rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
                rec.onerror = (e) => reject(e.error ?? new Error("MediaRecorder failed"));
                rec.onstop = () => {
                  const reader = new FileReader();
                  reader.onload = () => resolve(reader.result);
                  reader.onerror = () => reject(reader.error);
                  reader.readAsDataURL(new Blob(chunks, { type: "video/mp4" }));
                };
                v.onended = () => rec.stop();
                rec.start(1000);
              } catch (err) {
                reject(err);
              }
            },
            { once: true },
          );
          v.play().catch(reject);
        }),
      (seconds + 30) * 1000,
    );
    const bytes = Buffer.from(dataUrl.slice(dataUrl.indexOf(",") + 1), "base64");
    if (bytes.length === 0) throw new Stop("The MP4 came out empty.");
    await writeFile(MP4_FILE, bytes);
  } finally {
    await page.close();
  }
}

async function record() {
  const base = baseUrl();
  await checkServer(base);
  const devPaths = await devRunPaths();
  await mkdir(OUT_DIR, { recursive: true });

  const browser = await chromium.launch();
  let video = null;
  let ok = false;
  let seconds = 0;
  try {
    const context = await browser.newContext({
      viewport: SIZE,
      recordVideo: { dir: OUT_DIR, size: SIZE },
    });
    const page = await context.newPage();
    video = page.video();
    let current = null;
    try {
      for (const shot of SHOTS) {
        const path = devPaths[shot.path] ?? shot.path;
        if (path !== current) {
          const res = await page.goto(base + path, { waitUntil: "networkidle" });
          if (!res || !res.ok()) throw new Stop(`${path} answered ${res ? res.status() : "nothing"}.`);
          current = path;
        }
        await setCaption(page, shot.caption);
        await act(page, shot);
        await page.waitForTimeout(shot.seconds * 1000);
      }
      ok = true;
    } finally {
      await context.close();
    }
    const raw = video ? await video.path() : null;
    if (!ok || !raw) throw new Stop("Recording did not finish.");
    await rename(raw, OUT_FILE);
    seconds = await videoSeconds(browser, OUT_FILE);
    if (seconds <= MAX_SECONDS) {
      console.log("Re-encoding as MP4 (takes as long as the video)...");
      await toMp4(browser, OUT_FILE, seconds);
    }
  } finally {
    await browser.close();
  }

  console.log(`Wrote ${OUT_FILE} (about ${seconds.toFixed(1)} s).`);
  if (seconds > MAX_SECONDS) {
    throw new Stop(`The video runs about ${seconds.toFixed(1)} s, over ${MAX_SECONDS} s. Shorten the shots.`, {
      keepVideo: true,
    });
  }
  console.log(`Wrote ${MP4_FILE}. Upload this one to GitHub.`);
}

record().catch(async (err) => {
  // Remove any half-written raw recording so a failed run leaves no video behind.
  // A finished but over-long video stays, so it can be watched.
  if (!err?.keepVideo) {
    for (const name of await readdir(OUT_DIR).catch(() => [])) {
      if (!KEEP.has(name)) await rm(join(OUT_DIR, name), { force: true });
    }
  }
  console.error(err instanceof Stop ? err.message : err);
  process.exit(1);
});
