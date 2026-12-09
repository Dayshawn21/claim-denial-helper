import Link from "next/link";
import { listRuns } from "@/lib/api";
import { ActionChip } from "../action";
import { titleCase } from "../format";
import { Stamp } from "../stamp";

export default async function RunsPage() {
  const result = await listRuns();
  // A replay file of another format answers not_found: no runs, not a dead API.
  const runs = result.kind === "ok" ? result.data : [];

  return (
    <>
      <div className="page-head">
        <h1>All saved runs</h1>
        {runs.length > 0 && (
          <p className="muted">
            {runs.length} {runs.length === 1 ? "run" : "runs"}, newest first. Open one to check
            its evidence.
          </p>
        )}
      </div>
      {result.kind === "unavailable" ? (
        <p className="notice error">The API is not reachable.</p>
      ) : runs.length === 0 ? (
        <p className="notice">No saved runs.</p>
      ) : (
        <div className="table-card">
          <table className="runs">
            <thead>
              <tr>
                <th scope="col">Case</th>
                <th scope="col">Recommendation</th>
                <th scope="col">Criterion</th>
                <th scope="col">Saved</th>
                <th scope="col">Model</th>
                <th scope="col" className="num">
                  Cost
                </th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td>
                    <Link href={`/runs/${run.id}`} className="row-link">
                      {run.case_id}
                    </Link>
                  </td>
                  <td>
                    <ActionChip action={run.action} fallback={run.decision_outcome} />
                  </td>
                  <td>
                    {run.criterion_id ? (
                      <span className="carbon">{run.criterion_id}</span>
                    ) : (
                      <span className="muted">None</span>
                    )}
                  </td>
                  <td>
                    <Stamp ts={run.ts} />
                  </td>
                  <td>
                    {run.response_model ? (
                      <span className="carbon">{run.response_model}</span>
                    ) : (
                      <span className="muted">Not Recorded</span>
                    )}
                    <span className="muted"> &middot; {titleCase(run.effort)}</span>
                  </td>
                  <td className="num">
                    {run.cost_usd === null ? (
                      <span className="muted">Not Recorded</span>
                    ) : (
                      <span className="carbon">${run.cost_usd}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
