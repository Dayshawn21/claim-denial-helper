import "server-only";

import replayFile from "@/data/replay.json";
import { replayGet, type ReplayData } from "./replay";

// Typed reads from the FastAPI backend, or, with CDH_REPLAY=1, from the exported
// replay file (the public build: no API, no database). Server components only:
// the browser never calls the API, and no API address or response body reaches
// the page.

const API_URL = process.env.CDH_API_URL ?? "http://127.0.0.1:8000";
const REPLAY = process.env.CDH_REPLAY === "1";

export type Result<T> =
  | { kind: "ok"; data: T }
  | { kind: "not_found" }
  | { kind: "unavailable" };

export type CaseSummary = {
  case_id: string;
  split: "dev" | "heldout";
  title: string | null;
};

export type RunSummary = {
  id: number;
  case_id: string;
  ts: string;
  decision_outcome: string;
  action: string | null;
  criterion_id: string | null;
  review_outcome: string | null;
  response_model: string | null;
  effort: string;
  cost_usd: number | null;
};

export type Fact = { ref: string; text: string };
export type Mismatch = { where: string; kind: string; text: string };
export type Check = { passed: boolean; mismatches: Mismatch[] };
export type Deadline =
  | { deadline: string; steps: string[] }
  | { missing: string[] }
  | { reversed: string[] }
  | { no_appeal: string[] };

export type Review = {
  case_id: string;
  action: string | null;
  criterion_id: string | null;
  field_ids: string[];
  status: string;
  outcome: string;
  facts: Fact[];
  prose: string | null;
  question: string | null;
  check: Check | null;
  deadline: Deadline;
  reason: string | null;
};

export type CodeRule = {
  criterion_id: string;
  code_type: "CARC" | "RARC";
  code: string;
  paraphrase: string | null;
};

export type RunDoc = {
  outcome?: string;
  action?: string | null;
  criterion_id?: string | null;
  field_ids?: string[] | null;
  prose?: string | null;
  reason?: string | null;
};

export type RunDetail = RunSummary & {
  source_file: string;
  prompt_sha256: string;
  doc: RunDoc;
  review: Review | null;
  review_source: "stored" | "rebuilt" | null;
  code_rule: CodeRule | null;
};

export type Source = { document?: string; date?: string };

export type CaseField = {
  label: string;
  documented: boolean;
  value: unknown;
  source?: Source | null;
};

export type CaseRecord = {
  case_id: string;
  title?: string;
  claim: Record<string, CaseField>;
  remit: Record<string, CaseField>;
  record: Record<string, CaseField>;
};

export type ResponsibilityView = {
  display_label: string;
  note: string;
  source_field_id: string;
  group_code: string | null;
  group_label: string | null;
  responsibility: string | null;
  missing: string | null;
};

export type CaseResponse = { case: CaseRecord; responsibility: ResponsibilityView };

export type PolicyChunk = {
  criterion_id: string;
  document_id: string;
  title?: string;
  version?: string;
  contractor?: string;
  jurisdiction?: string;
  effective_date?: string;
  end_date?: string | null;
  section?: string;
  summary?: string;
  text?: string;
  url?: string;
};

async function get<T>(path: string): Promise<Result<T>> {
  if (REPLAY) return replayGet(replayFile as ReplayData, path) as Result<T>;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  } catch {
    return { kind: "unavailable" };
  }
  if (res.ok) {
    try {
      return { kind: "ok", data: (await res.json()) as T };
    } catch {
      return { kind: "unavailable" };
    }
  }
  // 422 is a malformed id or parameter: nothing to show, same as not found.
  if (res.status === 404 || res.status === 422) return { kind: "not_found" };
  return { kind: "unavailable" };
}

export const listCases = () => get<CaseSummary[]>("/cases");

export const listRuns = () => get<RunSummary[]>("/runs");

export const getRun = (runId: string) =>
  get<RunDetail>(`/runs/${encodeURIComponent(runId)}`);

export const getCase = (caseId: string) =>
  get<CaseResponse>(`/cases/${encodeURIComponent(caseId)}`);

export const getPolicy = (dateOfService: string) =>
  get<PolicyChunk[]>(`/policy?date_of_service=${encodeURIComponent(dateOfService)}`);
