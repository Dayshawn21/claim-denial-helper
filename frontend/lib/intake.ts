import type {
  CaseRecord,
  CodeRule,
  PolicyChunk,
  ResponsibilityView,
} from "./api";

// Local intake (feature 10b). On only with CDH_LOCAL_INTAKE=1, and never in the
// public replay build (CDH_REPLAY=1), whatever else is set.
export function intakeEnabled(env: Record<string, string | undefined>): boolean {
  return env.CDH_LOCAL_INTAKE === "1" && env.CDH_REPLAY !== "1";
}

export type IntakeError = { path: string; message: string };

export type IntakeRun = {
  case_id: string;
  outcome: string;
  action: string | null;
  criterion_id: string | null;
  field_ids: string[] | null;
  prose: string | null;
  reason: string | null;
  review: unknown;
  effort: string;
  response_model: string | null;
  cost_usd: number | null;
  ts: string;
};

export type IntakeData = {
  run: IntakeRun;
  case: CaseRecord;
  responsibility: ResponsibilityView;
  criterion: PolicyChunk | null;
  code_rule: CodeRule | null;
  saved: string;
};

export type IntakeResult =
  | { kind: "idle" }
  | { kind: "ok"; data: IntakeData }
  | { kind: "invalid"; errors: IntakeError[] }
  | { kind: "disabled" }
  | { kind: "unavailable" }
  | { kind: "failed" };

const isError = (e: unknown): e is IntakeError =>
  typeof e === "object" &&
  e !== null &&
  typeof (e as IntakeError).path === "string" &&
  typeof (e as IntakeError).message === "string";

// Maps the API's answer to what the page shows. `body` is the parsed JSON, or
// undefined when the body was not JSON.
export function intakeResultFrom(status: number, body: unknown): IntakeResult {
  if (status === 404) return { kind: "disabled" };
  if (status === 422) {
    const errors = (body as { errors?: unknown } | undefined)?.errors;
    if (Array.isArray(errors) && errors.length > 0 && errors.every(isError)) {
      return { kind: "invalid", errors };
    }
    return { kind: "failed" };
  }
  if (status !== 200 || typeof body !== "object" || body === null) return { kind: "failed" };
  const data = body as Partial<IntakeData>;
  if (!data.run || !data.case || !data.responsibility || typeof data.saved !== "string") {
    return { kind: "failed" };
  }
  return { kind: "ok", data: data as IntakeData };
}

export const INTAKE_MESSAGE = {
  disabled: "Local intake is off.",
  unavailable: "The API is not reachable.",
  failed: "Intake failed.",
} as const;
