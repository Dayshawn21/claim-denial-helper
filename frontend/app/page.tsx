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

  const exampleRunId = rows.find((r) => r.case.case_id === EXAMPLE_CASE)?.newest?.id;

  return (
    <>
      <PageHead exampleRunId={exampleRunId} />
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

// The case the intro points to first: the remittance rules out an appeal, so the
// right move is to correct the claim, which shows the tool is not an appeal generator.
const EXAMPLE_CASE = "HO-12";

function PageHead({ exampleRunId }: { exampleRunId?: number }) {
  return (
    <div className="page-head intro">
      <h1>Should billing staff correct this claim, gather documentation, or appeal?</h1>
      <p className="muted">
        Each case is a synthetic Medicare claim for an epidural steroid injection, denied under
        one coverage policy (LCD L39240). The tool picks one of those three next steps, shows the
        remittance and medical-record evidence behind it, and leaves any appeal as a draft for a
        person to review. These are saved runs: nothing here calls the model.
      </p>
      {exampleRunId !== undefined ? (
        <p>
          New here? Start with{" "}
          <Link href={`/runs/${exampleRunId}`} className="row-link">
            {EXAMPLE_CASE}
          </Link>
          . The claim was rejected for a missing diagnosis and can&rsquo;t be appealed, so the tool
          says to correct it and resubmit.
        </p>
      ) : null}
    </div>
  );
}
