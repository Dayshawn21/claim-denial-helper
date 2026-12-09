import type { Check, Deadline, ResponsibilityView, Review } from "@/lib/api";
import { ACTIONS, ACTION_LABEL, isAction } from "./action";

// Review pieces shared by a saved run (/runs/[runId]) and a local intake result
// (/intake). Plain components: every value is rendered as text.

// The signature: the verdict is the top sheet of a three-part form, and the
// chosen action's copy colour shows behind it.
export function Recommendation({ review }: { review: Review }) {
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

export function DeadlineView({ deadline }: { deadline: Deadline }) {
  if ("no_appeal" in deadline) {
    return (
      <p className="deadline-missing">
        No redetermination deadline. The remittance says this claim has no appeal rights (
        <span className="carbon">{deadline.no_appeal.join(", ")}</span>): correct it and submit
        it again.
      </p>
    );
  }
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

export function ResponsibilityPanel({ r }: { r: ResponsibilityView }) {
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

export function CheckView({ check }: { check: Check | null }) {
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
