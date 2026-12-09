import Link from "next/link";
import { listCases, listRuns } from "@/lib/api";
import { newestRunByCase } from "@/lib/picker";
import { ActionChip } from "./action";
import { titleCase } from "./format";

const SPLIT_LABEL: Record<string, string> = { dev: "Dev pair", heldout: "Held-out" };

export default async function CasePickerPage() {
  const [cases, runs] = await Promise.all([listCases(), listRuns()]);

  if (cases.kind === "unavailable" || runs.kind === "unavailable") {
    return (
      <>
        <PageHead />
        <p className="notice error">The API is not reachable.</p>
      </>
    );
  }
  const rows = newestRunByCase(
    cases.kind === "ok" ? cases.data : [],
    runs.kind === "ok" ? runs.data : [],
  );

  return (
    <>
      <PageHead />
      {rows.length === 0 ? (
        <p className="notice">No cases loaded.</p>
      ) : (
        <div className="table-card">
          <table className="runs">
            <thead>
              <tr>
                <th scope="col">Case</th>
                <th scope="col">Set</th>
                <th scope="col">Saved run</th>
                <th scope="col">Criterion</th>
                <th scope="col">Model</th>
                <th scope="col" className="num">
                  Cost
                </th>
                <th scope="col" className="num">
                  Runs
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ case: c, newest, count }) => (
                <tr key={c.case_id}>
                  <td>
                    {newest ? (
                      <Link href={`/runs/${newest.id}`} className="row-link">
                        {c.case_id}
                      </Link>
                    ) : (
                      <span className="carbon">{c.case_id}</span>
                    )}
                    {c.title ? <span className="muted small"> {c.title}</span> : null}
                  </td>
                  <td>{SPLIT_LABEL[c.split] ?? titleCase(c.split)}</td>
                  {newest ? (
                    <>
                      <td>
                        <ActionChip action={newest.action} fallback={newest.decision_outcome} />
                      </td>
                      <td>
                        {newest.criterion_id ? (
                          <span className="carbon">{newest.criterion_id}</span>
                        ) : (
                          <span className="muted">None</span>
                        )}
                      </td>
                      <td>
                        {newest.response_model ? (
                          <span className="carbon">{newest.response_model}</span>
                        ) : (
                          <span className="muted">Not Recorded</span>
                        )}
                        <span className="muted"> &middot; {titleCase(newest.effort)}</span>
                      </td>
                      <td className="num">
                        {newest.cost_usd === null ? (
                          <span className="muted">Not Recorded</span>
                        ) : (
                          <span className="carbon">${newest.cost_usd}</span>
                        )}
                      </td>
                    </>
                  ) : (
                    <td colSpan={4} className="muted">
                      No saved run
                    </td>
                  )}
                  <td className="num">{count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function PageHead() {
  return (
    <div className="page-head">
      <h1>Pick a case</h1>
      <p className="muted">
        Synthetic CO-50 denials. Each case opens its newest saved run: a decision made earlier
        and stored, with the model, effort and cost it took. Nothing here runs the model.
      </p>
    </div>
  );
}
