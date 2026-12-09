// Answers the API's read paths from the exported replay file
// (scripts/export_replay.py writes frontend/data/replay.json). Pure: no file or
// network access, so the public build needs neither the API nor the database.

export const REPLAY_FORMAT = 1;

export type ReplayData = {
  format: number;
  cases: unknown[];
  case: Record<string, unknown>;
  runs: unknown[];
  run: Record<string, unknown>;
  policy: Record<string, unknown>;
};

export type ReplayResult = { kind: "ok"; data: unknown } | { kind: "not_found" };

const NOT_FOUND: ReplayResult = { kind: "not_found" };

function entry(table: Record<string, unknown> | undefined, key: string): ReplayResult {
  // Own keys only: an id like "constructor" is not in the export.
  return table && Object.hasOwn(table, key) ? { kind: "ok", data: table[key] } : NOT_FOUND;
}

function decoded(text: string): string | null {
  try {
    return decodeURIComponent(text);
  } catch {
    return null;
  }
}

export function replayGet(data: ReplayData, path: string): ReplayResult {
  if (!data || data.format !== REPLAY_FORMAT) return NOT_FOUND;
  const [pathname, query = ""] = path.split("?", 2);
  if (pathname === "/cases" && !query) return { kind: "ok", data: data.cases };
  if (pathname === "/runs" && !query) return { kind: "ok", data: data.runs };
  if (pathname === "/policy") {
    const dos = new URLSearchParams(query).get("date_of_service");
    return dos ? entry(data.policy, dos) : NOT_FOUND;
  }
  const match = /^\/(cases|runs)\/([^/]+)$/.exec(pathname);
  if (!match || query) return NOT_FOUND;
  const id = decoded(match[2]);
  if (id === null) return NOT_FOUND;
  return entry(match[1] === "cases" ? data.case : data.run, id);
}
