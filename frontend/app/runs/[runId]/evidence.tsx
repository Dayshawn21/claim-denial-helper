"use client";

import { useId, useState, type ReactNode } from "react";
import type { CaseField, CodeRule, PolicyChunk } from "@/lib/api";

// Holds only open/closed state. Every value shown comes from the server page as props.

export type CriterionView =
  | { kind: "code_rule"; rule: CodeRule }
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
        <Toggle label={criterion.id}>
          <CriterionDetail view={criterion.view} />
        </Toggle>
      )}
      {fields.map((f) => (
        <Toggle key={f.id} label={f.id}>
          <FieldDetail id={f.id} view={f.view} />
        </Toggle>
      ))}
    </ul>
  );
}

function Toggle({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const regionId = useId();
  return (
    <li>
      <button
        type="button"
        className="cite"
        aria-expanded={open}
        aria-controls={regionId}
        onClick={() => setOpen(!open)}
      >
        {label}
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
      <dd className="mono">{id}</dd>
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
        {source && (source.document || source.date)
          ? [source.document, source.date].filter(Boolean).join(", ")
          : "No source recorded"}
      </dd>
    </dl>
  );
}

function Value({ value }: { value: unknown }): ReactNode {
  if (value === null || value === undefined) return "none";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) {
    if (value.length === 0) return "none";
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
  return String(value);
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
          <p className="big">
            {view.rule.code_type} {view.rule.code}
          </p>
          <p>{view.rule.paraphrase ?? "No paraphrase stored."}</p>
          <p className="muted">Project paraphrase, not official X12 text.</p>
        </>
      );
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
          <p className="big">{c.title ?? c.document_id}</p>
          <dl className="meta">
            <Row label="Document">{c.document_id}</Row>
            <Row label="Version">{c.version || "not recorded"}</Row>
            <Row label="Contractor">{c.contractor ?? "not recorded"}</Row>
            <Row label="Jurisdiction">{c.jurisdiction ?? "not recorded"}</Row>
            <Row label="Effective">{c.effective_date ?? "not recorded"}</Row>
            <Row label="Ends">{c.end_date ?? "no end date"}</Row>
            <Row label="Section">{c.section ?? "not recorded"}</Row>
            <Row label="Summary">{c.summary ?? "not recorded"}</Row>
          </dl>
          <h3>Verbatim text</h3>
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
