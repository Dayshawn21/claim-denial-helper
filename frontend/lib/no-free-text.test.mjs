import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join, sep } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

// The public replay accepts no free text (KICKOFF hard rule): no input boxes, no
// forms, no editable text and no server actions anywhere in the app, except the
// local intake under app/intake/, which must check the CDH_LOCAL_INTAKE gate.
const APP = fileURLToPath(new URL("../app/", import.meta.url));
// The trailing separator keeps the exemption to app/intake/ itself (F-56), not
// a sibling such as app/intake-old/.
const INTAKE = join(APP, "intake") + sep;
const BANNED = [/<input\b/i, /<textarea\b/i, /<form\b/i, /contentEditable/i, /["']use server["']/];

function sources(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory()
      ? sources(join(dir, e.name))
      : /\.(tsx|ts|jsx|js)$/.test(e.name)
        ? [join(dir, e.name)]
        : [],
  );
}

export function freeTextHits(text) {
  return BANNED.filter((re) => re.test(text)).map(String);
}

test("the app has pages to scan", () => {
  assert.ok(sources(APP).some((f) => f.endsWith("page.tsx")));
});

test("no public page or component accepts free text", () => {
  const hits = sources(APP)
    .filter((f) => !f.startsWith(INTAKE))
    .flatMap((f) =>
      freeTextHits(readFileSync(f, "utf8")).map((re) => `${f}: ${re}`),
    );
  assert.deepEqual(hits, []);
});

test("the local intake page and its server action both check the gate", () => {
  for (const name of ["page.tsx", "actions.ts"]) {
    const text = readFileSync(join(INTAKE, name), "utf8");
    assert.match(text, /intakeEnabled\(process\.env\)/, name);
  }
  assert.equal(join(APP, "intake-old", "page.tsx").startsWith(INTAKE), false);
  // The exemption is exactly app/intake/: it is the only place free text appears.
  const withText = sources(APP).filter((f) => freeTextHits(readFileSync(f, "utf8")).length);
  assert.ok(withText.length > 0 && withText.every((f) => f.startsWith(INTAKE)), withText.join());
});

test("the scan catches a form, a text box and a server action", () => {
  assert.equal(freeTextHits("<form action={x}>").length, 1);
  assert.equal(freeTextHits("<textarea />").length, 1);
  assert.equal(freeTextHits("<div contentEditable>").length, 1);
  assert.equal(freeTextHits('"use server";').length, 1);
  assert.deepEqual(freeTextHits("<p>Saved run</p>"), []);
});
