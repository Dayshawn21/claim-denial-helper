import type { CaseRecord, Review } from "./api";

const isStr = (v: unknown): v is string => typeof v === "string";
const isStrOrNull = (v: unknown) => v === null || typeof v === "string";

// A stored review comes from a saved file, so check it is complete before rendering.
// Anything incomplete falls back to the "Review unavailable" view.
export function renderableReview(value: unknown): Review | null {
  if (!value || typeof value !== "object") return null;
  const r = value as Record<string, unknown>;
  const d = r.deadline as Record<string, unknown> | null | undefined;
  // Same order as the renderer: a `no_appeal` key, then `reversed`, then `missing`, picks
  // that shape, whatever else is there.
  const deadlineOk =
    !!d &&
    typeof d === "object" &&
    ("no_appeal" in d
      ? Array.isArray(d.no_appeal) && d.no_appeal.length > 0 && d.no_appeal.every(isStr)
      : "reversed" in d
      ? Array.isArray(d.reversed) && d.reversed.every(isStr)
      : "missing" in d
        ? Array.isArray(d.missing) && d.missing.every(isStr)
        : isStr(d.deadline) && Array.isArray(d.steps) && d.steps.every(isStr));
  const c = r.check as Record<string, unknown> | null | undefined;
  const checkOk =
    c === null ||
    (!!c &&
      typeof c === "object" &&
      typeof c.passed === "boolean" &&
      Array.isArray(c.mismatches) &&
      c.mismatches.every(
        (m) => !!m && typeof m === "object" && isStr(m.where) && isStr(m.kind) && isStr(m.text),
      ));
  const ok =
    isStr(r.status) &&
    isStr(r.outcome) &&
    isStrOrNull(r.action) &&
    isStrOrNull(r.criterion_id) &&
    isStrOrNull(r.prose) &&
    isStrOrNull(r.question) &&
    isStrOrNull(r.reason) &&
    Array.isArray(r.field_ids) &&
    r.field_ids.every(isStr) &&
    Array.isArray(r.facts) &&
    r.facts.every((f) => !!f && typeof f === "object" && isStr(f.ref) && isStr(f.text)) &&
    deadlineOk &&
    checkOk;
  return ok ? (value as Review) : null;
}

// Saved-run values shown as text. A run document comes from an imported file, so a
// value of an unexpected type is reported, never passed to React or a string method.
export function shownText(value: unknown): string {
  if (value === null || value === undefined) return "none";
  if (typeof value === "string") return value || "none";
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return "not readable";
}

export function shownList(value: unknown): string {
  if (value === null || value === undefined) return "none";
  if (!Array.isArray(value) || !value.every(isStr)) return "not readable";
  return value.length ? value.join(", ") : "none";
}

// A case field by id, from the claim, remit or record section.
export function findField(record: CaseRecord, id: string) {
  for (const section of [record.claim, record.remit, record.record]) {
    // Own keys only: an id like "constructor" is not a field of the record.
    if (section && Object.hasOwn(section, id)) return section[id];
  }
  return undefined;
}
