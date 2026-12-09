import { notFound } from "next/navigation";
import {
  getCase,
  getPolicy,
  getRun,
  type Check,
  type Deadline,
  type ResponsibilityView,
  type Result,
  type CaseResponse,
  type Review,
  type RunDetail,
} from "@/lib/api";
import { findField, renderableReview, shownList, shownText } from "@/lib/review";
import { ACTIONS, ACTION_LABEL, isAction } from "../../action";
import { titleCase } from "../../format";
import { Stamp } from "../../stamp";
import CitedEvidence, { type CriterionView, type FieldView } from "./evidence";

const SOURCE_LABEL = {
  stored: "Saved review",
  rebuilt: "Rebuilt by code from the saved decision",
} as const;

export default async function RunReviewPage({ params }: PageProps<"/runs/[runId]">) {
  const { runId } = await params;
  if (!/^[1-9][0-9]*$/.test(runId)) notFound();

  const runResult = await getRun(runId);
  if (runResult.kind === "not_found") notFound();
  if (runResult.kind === "unavailable") {
    return <p className="notice error">The API is not reachable.</p>;
  }
  const run = runResult.data;
  const caseResult = await getCase(run.case_id);
  const record = caseResult.kind === "ok" ? caseResult.data.case : null;
  const review = renderableReview(run.review);

  return (
    <>
      <Header run={run} title={record?.title} reviewShown={review !== null} />
      <div className="review-grid">
        <section aria-labelledby="rec" className="area-rec">
          {review ? <Recommendation review={review} /> : <Unavailable run={run} />}
        </section>
        {review && (
          <section aria-labelledby="deadline" className="side deadline area-deadline">
            <h2 id="deadline" className="section-title">
              Redetermination deadline
            </h2>
            <DeadlineView deadline={review.deadline} />
          </section>
        )}
        {review && review.outcome !== "no_draft" && (
          <section aria-labelledby="evidence" className="evidence area-evidence">
            <h2 id="evidence" className="section-title">
              Evidence
            </h2>
            <h3 className="label">Cited criterion and record fields</h3>
            <CitedEvidence
              criterion={
                review.criterion_id
                  ? { id: review.criterion_id, view: await criterionView(run, review.criterion_id, caseResult) }
                  : null
              }
              fields={review.field_ids.map((id) => ({ id, view: fieldView(caseResult, id) }))}
            />
            <h3 className="label">Facts (written by code from stored values)</h3>
            {review.facts.length ? (
              <ul className="facts">
                {review.facts.map((f, i) => (
                  <li
                    key={`${f.ref}-${i}`}
                    className={isUndocumented(caseResult, f.ref) ? "missing" : undefined}
                  >
                    {f.text}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">No facts rendered.</p>
            )}
            <h3 className="label">Model prose</h3>
            <p className="prose">{review.prose ?? "No prose."}</p>
            {review.question && (
              <>
                <h3 className="label">Documentation question</h3>
                <p className="prose">{review.question}</p>
              </>
            )}
            <h3 className="label">Prose check</h3>
            <CheckView check={review.check} />
          </section>
        )}
        <Responsibility result={caseResult} />
      </div>
    </>
  );
}

function Header({
  run,
  title,
  reviewShown,
}: {
  run: RunDetail;
  title?: string;
  reviewShown: boolean;
}) {
  return (
    <div className="page-head run-head">
      <p className="label">Saved run &middot; not generated live</p>
      <h1>
        <span className="carbon case-id">{run.case_id}</span>
        {title ? <span className="case-title">{title}</span> : null}
      </h1>
      <dl className="meta-strip">
        <div>
          <dt>Saved</dt>
          <dd>
            <Stamp ts={run.ts} />
          </dd>
        </div>
        <div>
          <dt>Model</dt>
          <dd>
            {run.response_model ? (
              <span className="carbon">{run.response_model}</span>
            ) : (
              <span className="muted">Not Recorded</span>
            )}
          </dd>
        </div>
        <div>
          <dt>Effort</dt>
          <dd>{titleCase(run.effort)}</dd>
        </div>
        <div>
          <dt>Cost</dt>
          <dd>
            {run.cost_usd === null ? (
              <span className="muted">Not Recorded</span>
            ) : (
              <span className="carbon">${run.cost_usd}</span>
            )}
          </dd>
        </div>
        <div>
          <dt>Review source</dt>
          <dd>
            {titleCase(
              run.review_source && reviewShown
                ? SOURCE_LABEL[run.review_source]
                : run.review_source === "stored"
                  ? "Saved review is incomplete"
                  : "none",
            )}
          </dd>
        </div>
      </dl>
    </div>
  );
}

// The signature: the verdict is the top sheet of a three-part form, and the
// chosen action's copy colour shows behind it.
function Recommendation({ review }: { review: Review }) {
  const chosen = isAction(review.action) ? review.action : null;
  return (
    <div className={`copy-set on-${chosen ?? "none"}`}>
      <div className="sheet">
        <h2 id="rec" className="verdict">
          <span className="sr-only">Recommendation: </span>
          {chosen ? ACTION_LABEL[chosen] : review.action || "No decision"}
        </h2>
        <ol className="copies" aria-label="Possible actions">
          {ACTIONS.map((a) => (
            <li
              key={a}
              className={a === chosen ? `on copy-${a}` : undefined}
              aria-current={a === chosen ? "true" : undefined}
            >
              {ACTION_LABEL[a]}
            </li>
          ))}
        </ol>
        <dl className="meta">
          <dt>Outcome</dt>
          <dd className="carbon">{review.outcome}</dd>
          <dt>Status</dt>
          <dd className="carbon">{review.status}</dd>
        </dl>
        {review.reason && <p className="notice">{review.reason}</p>}
        {review.status === "blocked" &&
          (review.check === null ? (
            <p>Prose check was not run.</p>
          ) : (
            review.check.mismatches.length > 0 && <CheckView check={review.check} />
          ))}
      </div>
    </div>
  );
}

function Unavailable({ run }: { run: RunDetail }) {
  const d = run.doc;
  return (
    <div className="copy-set on-none">
      <div className="sheet">
        <h2 id="rec" className="sr-only">
          Recommendation
        </h2>
        <p className="notice error">Review unavailable for this run.</p>
        <dl className="meta">
          <dt>Decision outcome</dt>
          <dd>{shownText(d.outcome ?? run.decision_outcome)}</dd>
          <dt>Action</dt>
          <dd>{shownText(d.action)}</dd>
          <dt>Criterion</dt>
          <dd className="carbon">{shownText(d.criterion_id)}</dd>
          <dt>Field ids</dt>
          <dd className="carbon">{shownList(d.field_ids)}</dd>
          <dt>Reason</dt>
          <dd>{shownText(d.reason)}</dd>
        </dl>
      </div>
    </div>
  );
}

function DeadlineView({ deadline }: { deadline: Deadline }) {
  if ("reversed" in deadline) {
    return (
      <p className="deadline-missing">
        Deadline not computable. The documented receipt date is before the notice date.
      </p>
    );
  }
  if ("missing" in deadline) {
    return (
      <>
        <p className="deadline-missing">Deadline not computable. Missing:</p>
        <ul className="steps">
          {deadline.missing.map((m) => (
            <li key={m} className="carbon">
              {m}
            </li>
          ))}
        </ul>
      </>
    );
  }
  return (
    <>
      <p className="deadline-date carbon">{deadline.deadline}</p>
      <ol className="steps">
        {deadline.steps.map((s, i) => (
          <li key={i}>{s}</li>
        ))}
      </ol>
    </>
  );
}

function Responsibility({ result }: { result: Result<CaseResponse> }) {
  if (result.kind !== "ok") {
    return (
      <section aria-labelledby="resp" className="side area-resp">
        <h2 id="resp" className="section-title">
          Responsibility reported on the remittance
        </h2>
        <p className="notice error">
          {result.kind === "not_found"
            ? "The case record for this run was not found."
            : "Responsibility could not be loaded: the API is not reachable."}
        </p>
      </section>
    );
  }
  const r: ResponsibilityView = result.data.responsibility;
  return (
    <section aria-labelledby="resp" className="side area-resp">
      <h2 id="resp" className="section-title">
        {r.display_label}
      </h2>
      {r.missing ? (
        <p>{r.missing}</p>
      ) : (
        <dl className="meta">
          <dt>Group code</dt>
          <dd className="carbon">{r.group_code}</dd>
          <dt>Group label</dt>
          <dd className="carbon">{r.group_label}</dd>
          <dt>Responsibility</dt>
          <dd className="carbon">{r.responsibility}</dd>
        </dl>
      )}
      <p className="muted small">{r.note}</p>
    </section>
  );
}

function CheckView({ check }: { check: Check | null }) {
  if (check === null) return <p>Prose check was not run.</p>;
  if (check.passed)
    return <p className="status pass">Passed. No uncited numbers, dates, durations, or codes detected.</p>;
  return (
    <>
      <p className="status fail">
        Failed. These numbers, dates, durations, or codes are not among the cited facts:
      </p>
      <ul className="mismatches">
        {check.mismatches.map((m, i) => (
          <li key={i}>
            {m.where}: {m.kind} &ldquo;{m.text}&rdquo;
          </li>
        ))}
      </ul>
    </>
  );
}

// A fact whose ref is a case field the record does not document.
function isUndocumented(caseResult: Result<CaseResponse>, id: string): boolean {
  const view = fieldView(caseResult, id);
  return view.kind === "found" && !view.field.documented;
}

function fieldView(caseResult: Result<CaseResponse>, id: string): FieldView {
  if (caseResult.kind === "unavailable") return { kind: "case_unavailable" };
  if (caseResult.kind === "not_found") return { kind: "not_in_case" };
  const field = findField(caseResult.data.case, id);
  return field ? { kind: "found", field } : { kind: "not_in_case" };
}

async function criterionView(
  run: RunDetail,
  criterionId: string,
  caseResult: Result<CaseResponse>,
): Promise<CriterionView> {
  if (run.code_rule) return { kind: "code_rule", rule: run.code_rule };
  if (caseResult.kind === "unavailable") return { kind: "policy_unavailable" };
  if (caseResult.kind === "not_found") return { kind: "case_not_found" };
  const dos = caseResult.kind === "ok" ? findField(caseResult.data.case, "claim.date_of_service") : undefined;
  if (!dos || !dos.documented || typeof dos.value !== "string" || !dos.value) {
    return { kind: "no_date_of_service" };
  }
  const policy = await getPolicy(dos.value);
  if (policy.kind !== "ok") return { kind: "policy_unavailable" };
  const chunk = policy.data.find((c) => c.criterion_id === criterionId);
  return chunk ? { kind: "found", chunk } : { kind: "not_in_policy", dateOfService: dos.value };
}
