import Link from "next/link";
import { listRuns } from "@/lib/api";

export default async function RunsPage() {
  const result = await listRuns();

  return (
    <>
      <h1>Saved runs</h1>
      {result.kind !== "ok" ? (
        <p className="notice error">The API is not reachable.</p>
      ) : result.data.length === 0 ? (
        <p className="notice">No saved runs. Load them with scripts/load_db.py.</p>
      ) : (
        <table className="runs">
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col">Saved (UTC)</th>
              <th scope="col">Decision</th>
            </tr>
          </thead>
          <tbody>
            {result.data.map((run) => (
              <tr key={run.id}>
                <td>
                  <Link href={`/runs/${run.id}`}>{run.case_id}</Link>
                </td>
                <td>{run.ts}</td>
                <td>{run.action ?? run.decision_outcome}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
