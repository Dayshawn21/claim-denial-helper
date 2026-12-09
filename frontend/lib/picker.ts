// One row per case for the case picker: the case's newest saved run and how many
// it has. Relies on /runs order (newest first: ts DESC, id DESC, backend/db.py),
// so the first run seen for a case is its newest; it does not re-sort.

export type PickerCase = { case_id: string; split: string; title: string | null };
export type PickerRun = { id: number; case_id: string };

export type PickerRow<C, R> = { case: C; newest: R | null; count: number };

export function newestRunByCase<C extends PickerCase, R extends PickerRun>(
  cases: C[],
  runs: R[],
): PickerRow<C, R>[] {
  const newest = new Map<string, R>();
  const count = new Map<string, number>();
  for (const run of runs) {
    if (!newest.has(run.case_id)) newest.set(run.case_id, run);
    count.set(run.case_id, (count.get(run.case_id) ?? 0) + 1);
  }
  // Dev cases first, then held-out, each by case id.
  const order = (c: PickerCase) => (c.split === "dev" ? 0 : 1);
  return [...cases]
    .sort((a, b) => order(a) - order(b) || a.case_id.localeCompare(b.case_id))
    .map((c) => ({
      case: c,
      newest: newest.get(c.case_id) ?? null,
      count: count.get(c.case_id) ?? 0,
    }));
}
