# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Billing staff (primary):** a billing team member working a Medicare
  medical-necessity denial (CO-50). They need to decide whether to correct the
  claim, gather documentation, or appeal, and to see the evidence and the filing
  deadline behind that choice.
- **Portfolio reviewers (secondary):** open the public read-only replay, pick a
  seeded case, click through the evidence. The design serves them best by
  looking and working like a real staff tool.

## Product Purpose

Recommend one of three actions for a denied claim and link that recommendation
to the exact policy criterion (LCD L39240 / article A58993, Noridian JF) and the
exact medical-record fields. Draft an appeal for human review only when the
record supports one. Success: a staff member can trust or reject the
recommendation by checking its cited evidence in seconds.

## Positioning

Every claim on screen is traceable: facts are rendered by code from stored
values, the model's prose is checked for uncited numbers, dates and codes, and
the deadline is computed by code, never by the model.

## Operating Context

Two screens today: a list of saved runs and a run review page (recommendation,
redetermination deadline, responsibility from the remittance, cited evidence,
code-rendered facts, model prose, prose check). Read-only; the browser never
calls the API directly.

## Capabilities and Constraints

- Next.js 16 App Router, TypeScript, plain CSS (no UI library).
- Synthetic data only; the UI must say so.
- Terminology: CARC, RARC, group code, redetermination, criterion id, field id.
- Out of scope for the redesign: new data, new features, editing.

## Brand Commitments

Name: "Claim Denial Helper". No logo, color or font is fixed.

## Evidence on Hand

Seeded cases DEV-A, DEV-B and HO-01..HO-13 under `data/`; saved runs in the
database. No testimonials, customers or metrics exist; do not invent any.

## Product Principles

1. Evidence before assertion: the verdict is always one click from its source.
2. Show what is missing as plainly as what is present.
3. Code-rendered facts and model prose are visibly different things.
4. Dense and calm, like a work tool used all day.

## Accessibility & Inclusion

Keep existing keyboard and ARIA behavior (expandable citations, labelled
sections). Meet WCAG AA contrast.
