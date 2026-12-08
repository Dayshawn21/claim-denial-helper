"use client";

import { useId, useState, type ReactNode } from "react";
import type { CaseField, CodeRule, PolicyChunk } from "@/lib/api";

// Holds only open/closed state. Every value shown comes from the server page as props.

export type CriterionView =
  | { kind: "code_rule"; rule: CodeRule }
  | { kind: "case_not_found" }
  | { kind: "no_date_of_service" }
  | { kind: "policy_unavailable" }
  | { kind: "not_in_policy"; dateOfService: string }
  | { kind: "found"; chunk: PolicyChunk };

export type FieldView =
  | { kind: "found"; field: CaseField }
  | { kind: "not_in_case" }
  | { kind: "case_unavailable" };

type Props = {
  criterion: { id: string; view: CriterionView } | null;
  fields: { id: string; view: FieldView }[];
};

export default function CitedEvidence({ criterion, fields }: Props) {
  if (!criterion && fields.length === 0) {
    return <p className="muted">No criterion or record fields were cited.</p>;
  }
  return (
    <ul className="cited">
      {criterion && (
        <Toggle label={criterion.id} {...criterionCaption(criterion.view)}>
          <CriterionDetail view={criterion.view} />
        </Toggle>
      )}
      {fields.map((f) => (
        <Toggle key={f.id} label={f.id} {...fieldCaption(f.view)}>
          <FieldDetail id={f.id} view={f.view} />
        </Toggle>
      ))}
    </ul>
  );
}

// Caption and dot for the closed row. A filled dot means the cited item was found
// and documented; a hollow one means it is missing, so gaps read at a glance.
type Caption = { caption: string; present: boolean };

function fieldCaption(view: FieldView): Caption {
  if (view.kind === "found") {
    return {
      caption: view.field.documented ? view.field.label : `${view.field.label}: not documented`,
      present: view.field.documented,
    };
  }
  if (view.kind === "not_in_case") return { caption: "Not in this case record", present: false };
  return { caption: "Case record could not be loaded", present: false };
}

function criterionCaption(view: CriterionView): Caption {
  switch (view.kind) {
    case "found":
      return { caption: view.chunk.summary ?? view.chunk.title ?? view.chunk.document_id, present: true };
    case "code_rule":
      return { caption: `${view.rule.code_type} ${view.rule.code}`, present: true };
    case "not_in_policy":
      return { caption: "Not in the policy in effect", present: false };
    case "case_not_found":
      return { caption: "Case record not found", present: false };
    case "no_date_of_service":
      return { caption: "No date of service to select policy", present: false };
    case "policy_unavailable":
      return { caption: "Policy text could not be loaded", present: false };
  }
}

function Toggle({ label, caption, present, children }: Caption & { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const regionId = useId();
  return (
    <li className={present ? undefined : "cite-missing"}>
      <button
        type="button"
        className="cite"
        aria-expanded={open}
        aria-controls={regionId}
        onClick={() => setOpen(!open)}
      >
        <span className={present ? "dot" : "dot dot-missing"} aria-hidden="true" />
        <span className="cite-id">{label}</span>
        <span className="cite-caption">{caption}</span>
        <svg className="chevron" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
          <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      <div id={regionId} className="detail" hidden={!open}>
        {open && children}
      </div>
    </li>
  );
}

function FieldDetail({ id, view }: { id: string; view: FieldView }) {
  if (view.kind === "not_in_case") return <p>Field not in this case record.</p>;
  if (view.kind === "case_unavailable") {
    return <p>The case record could not be loaded: the API is not reachable.</p>;
  }
  const { field } = view;
  const source = field.source;
  return (
    <dl className="meta">
      <dt>Label</dt>
      <dd>{field.label}</dd>
      <dt>Field id</dt>
      <dd className="carbon">{id}</dd>
      <dt>Status</dt>
      <dd>{field.documented ? "Documented" : "Not documented in the record"}</dd>
      {field.documented && (
        <>
          <dt>Value</dt>
          <dd className="value">
            <Value value={field.value} />
          </dd>
        </>
      )}
      <dt>Source</dt>
      <dd>
        <Recorded
          value={source ? [source.document, source.date].filter(Boolean).join(", ") : null}
          missing="No source recorded"
        />
      </dd>
    </dl>
  );
}

// Stored scalars print in carbon; an empty value's placeholder is UI copy, so it stays muted sans.
function Value({ value }: { value: unknown }): ReactNode {
  if (value === null || value === undefined) return <span className="muted">None</span>;
  if (typeof value === "string") return <span className="carbon">{value}</span>;
  if (typeof value === "number" || typeof value === "boolean") {
    return <span className="carbon">{String(value)}</span>;
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="muted">None</span>;
    return (
      <ul>
        {value.map((item, i) => (
          <li key={i}>
            <Value value={item} />
          </li>
        ))}
      </ul>
    );
  }
  if (typeof value === "object") {
    return (
      <dl className="meta">
        {Object.entries(value as Record<string, unknown>).map(([k, v]) => (
          <Row key={k} label={k}>
            <Value value={v} />
          </Row>
        ))}
      </dl>
    );
  }
  return <span className="carbon">{String(value)}</span>;
}

// A record value prints in carbon; its placeholder is UI copy, so it stays muted sans.
function Recorded({ value, missing }: { value: string | null | undefined; missing: string }) {
  return value ? <span className="carbon">{value}</span> : <span className="muted">{missing}</span>;
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </>
  );
}

function CriterionDetail({ view }: { view: CriterionView }) {
  switch (view.kind) {
    case "code_rule":
      return (
        <>
          <p className="detail-title carbon">
            {view.rule.code_type} {view.rule.code}
          </p>
          <p>{view.rule.paraphrase ?? "No paraphrase stored."}</p>
          <p className="muted">Project paraphrase, not official X12 text.</p>
        </>
      );
    case "case_not_found":
      return <p>The case record for this run was not found, so policy evidence cannot be selected.</p>;
    case "no_date_of_service":
      return <p>Date of service is missing, so policy evidence cannot be selected.</p>;
    case "policy_unavailable":
      return <p>Policy text could not be loaded: the API is not reachable.</p>;
    case "not_in_policy":
      return (
        <p>Criterion text not found in the policy in effect on {view.dateOfService}.</p>
      );
    case "found": {
      const c = view.chunk;
      const url = c.url && /^https?:\/\//.test(c.url) ? c.url : null;
      return (
        <>
          <p className="detail-title">{c.title ?? c.document_id}</p>
          <dl className="meta">
            <Row label="Document">
              <Recorded value={c.document_id} missing="not recorded" />
            </Row>
            <Row label="Version">
              <Recorded value={c.version} missing="not recorded" />
            </Row>
            <Row label="Contractor">{c.contractor ?? "not recorded"}</Row>
            <Row label="Jurisdiction">
              <Recorded value={c.jurisdiction} missing="not recorded" />
            </Row>
            <Row label="Effective">
              <Recorded value={c.effective_date} missing="not recorded" />
            </Row>
            <Row label="Ends">
              <Recorded value={c.end_date} missing="no end date" />
            </Row>
            <Row label="Section">{c.section ?? "not recorded"}</Row>
            <Row label="Summary">{c.summary ?? "not recorded"}</Row>
          </dl>
          <h4 className="label">Verbatim text</h4>
          <p className="verbatim">{c.text ?? "No text stored."}</p>
          {url && (
            <p>
              <a href={url} rel="noreferrer" target="_blank">
                Source document
              </a>
            </p>
          )}
        </>
      );
    }
  }
}
