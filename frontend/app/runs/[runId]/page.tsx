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
import CitedEvidence, { type CriterionView, type FieldView } from "./evidence";

const ACTION_LABEL: Record<string, string> = {
  correct: "Correct the claim",
  gather: "Gather documentation",
  appeal: "Appeal",
};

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
      <section aria-labelledby="rec">
        <h2 id="rec">Recommendation</h2>
        {review ? <Recommendation review={review} /> : <Unavailable run={run} />}
      </section>
      {review && (
        <section aria-labelledby="deadline">
          <h2 id="deadline">Redetermination deadline</h2>
          <DeadlineView deadline={review.deadline} />
        </section>
      )}
      <Responsibility result={caseResult} />
      {review && review.outcome !== "no_draft" && (
        <section aria-labelledby="evidence">
          <h2 id="evidence">Evidence</h2>
          <h3>Cited criterion and record fields</h3>
          <CitedEvidence
            criterion={
              review.criterion_id
                ? { id: review.criterion_id, view: await criterionView(run, review.criterion_id, caseResult) }
                : null
            }
            fields={review.field_ids.map((id) => ({ id, view: fieldView(caseResult, id) }))}
          />
          <h3>Facts (written by code from stored values)</h3>
          {review.facts.length ? (
            <ul>
              {review.facts.map((f, i) => (
                <li key={`${f.ref}-${i}`}>{f.text}</li>
              ))}
            </ul>
          ) : (
            <p className="muted">No facts rendered.</p>
          )}
          <h3>Model prose</h3>
          <p>{review.prose ?? "No prose."}</p>
          {review.question && (
            <>
              <h3>Documentation question</h3>
              <p>{review.question}</p>
            </>
          )}
          <h3>Prose check</h3>
          <CheckView check={review.check} />
        </section>
      )}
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
    <>
      <h1>
        {run.case_id}
        {title ? `: ${title}` : ""}
      </h1>
      <dl className="meta">
        <dt>Saved (UTC)</dt>
        <dd>{run.ts}</dd>
        <dt>Model</dt>
        <dd>{run.response_model ?? "not recorded"}</dd>
        <dt>Effort</dt>
        <dd>{run.effort}</dd>
        <dt>Cost</dt>
        <dd>{run.cost_usd === null ? "not recorded" : `$${run.cost_usd}`}</dd>
        <dt>Review source</dt>
        <dd>
          {run.review_source && reviewShown
            ? SOURCE_LABEL[run.review_source]
            : run.review_source === "stored"
              ? "Saved review is incomplete"
              : "none"}
        </dd>
      </dl>
    </>
  );
}

function Recommendation({ review }: { review: Review }) {
  return (
    <>
      <p className="big">
        {review.action ? (ACTION_LABEL[review.action] ?? review.action) : "No decision"}
      </p>
      <dl className="meta">
        <dt>Outcome</dt>
        <dd>{review.outcome}</dd>
        <dt>Status</dt>
        <dd>{review.status}</dd>
      </dl>
      {review.reason && <p className="notice">{review.reason}</p>}
      {review.status === "blocked" &&
        (review.check === null ? (
          <p>Prose check was not run.</p>
        ) : (
          review.check.mismatches.length > 0 && <CheckView check={review.check} />
        ))}
    </>
  );
}

function Unavailable({ run }: { run: RunDetail }) {
  const d = run.doc;
  return (
    <>
      <p className="notice error">Review unavailable for this run.</p>
      <dl className="meta">
        <dt>Decision outcome</dt>
        <dd>{shownText(d.outcome ?? run.decision_outcome)}</dd>
        <dt>Action</dt>
        <dd>{shownText(d.action)}</dd>
        <dt>Criterion</dt>
        <dd className="mono">{shownText(d.criterion_id)}</dd>
        <dt>Field ids</dt>
        <dd className="mono">{shownList(d.field_ids)}</dd>
        <dt>Reason</dt>
        <dd>{shownText(d.reason)}</dd>
      </dl>
    </>
  );
}

function DeadlineView({ deadline }: { deadline: Deadline }) {
  if ("missing" in deadline) {
    return (
      <>
        <p>Deadline not computable. Missing:</p>
        <ul>
          {deadline.missing.map((m) => (
            <li key={m} className="mono">
              {m}
            </li>
          ))}
        </ul>
      </>
    );
  }
  return (
    <>
      <p className="big">{deadline.deadline}</p>
      <ol>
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
      <section aria-labelledby="resp">
        <h2 id="resp">Responsibility reported on the remittance</h2>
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
    <section aria-labelledby="resp">
      <h2 id="resp">{r.display_label}</h2>
      {r.missing ? (
        <p>{r.missing}</p>
      ) : (
        <dl className="meta">
          <dt>Group code</dt>
          <dd className="mono">{r.group_code}</dd>
          <dt>Group label</dt>
          <dd>{r.group_label}</dd>
          <dt>Responsibility</dt>
          <dd>{r.responsibility}</dd>
        </dl>
      )}
      <p className="muted">{r.note}</p>
    </section>
  );
}

function CheckView({ check }: { check: Check | null }) {
  if (check === null) return <p>Prose check was not run.</p>;
  if (check.passed) return <p className="pass">Passed. No uncited numbers, dates, durations, or codes detected.</p>;
  return (
    <>
      <p className="fail">Failed. These numbers, dates, durations, or codes are not among the cited facts:</p>
      <ul>
        {check.mismatches.map((m, i) => (
          <li key={i}>
            {m.where}: {m.kind} &ldquo;{m.text}&rdquo;
          </li>
        ))}
      </ul>
    </>
  );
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
  const dos = caseResult.kind === "ok" ? findField(caseResult.data.case, "claim.date_of_service") : undefined;
  if (!dos || !dos.documented || typeof dos.value !== "string" || !dos.value) {
    return { kind: "no_date_of_service" };
  }
  const policy = await getPolicy(dos.value);
  if (policy.kind !== "ok") return { kind: "policy_unavailable" };
  const chunk = policy.data.find((c) => c.criterion_id === criterionId);
  return chunk ? { kind: "found", chunk } : { kind: "not_in_policy", dateOfService: dos.value };
}
