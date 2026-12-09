"use server";

import { intakeEnabled, intakeResultFrom, type IntakeResult } from "@/lib/intake";

// Local intake only. Checks the gate again: a server action is reachable by POST
// even when its page is not. The browser never calls the API itself.
const API_URL = process.env.CDH_API_URL ?? "http://127.0.0.1:8000";

export async function submitIntake(_prev: IntakeResult, form: FormData): Promise<IntakeResult> {
  if (!intakeEnabled(process.env)) return { kind: "disabled" };
  const text = form.get("case_json");
  if (typeof text !== "string" || text.trim() === "") {
    return { kind: "invalid", errors: [{ path: "case", message: "Paste a case JSON first." }] };
  }
  let res: Response;
  try {
    res = await fetch(`${API_URL}/intake`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ case_json: text }),
      cache: "no-store",
    });
  } catch {
    return { kind: "unavailable" };
  }
  let body: unknown;
  try {
    body = await res.json();
  } catch {
    body = undefined;
  }
  return intakeResultFrom(res.status, body);
}
