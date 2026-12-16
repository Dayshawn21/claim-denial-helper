# Seed data

Everything about patients and claims here is synthetic. Policy text is quoted from public CMS documents.

| Path | What it is |
| --- | --- |
| `policy/L39240_R5_JF.json` | Chunks of LCD L39240 (R5, effective 2026-04-16) and billing article A58993 (R6, effective 2025-09-11), Noridian JF. One chunk per criterion, each with contractor, jurisdiction, document id, version, and effective/end dates. CPT descriptors are not stored (AMA license). |
| `payer/original_medicare.json` | Payer and contractor (Noridian JF, contract 03102, MAC B, Arizona), redetermination parameters with their Ch. 29 source, and the responsibility label. |
| `codes/carc_rarc.json` | Only the group codes, CARCs and RARCs the cases use, as short paraphrases (not X12 text). |
| `cases/dev/` | The development pair. DEV-A and DEV-B differ only in `rec.conservative_care`. |
| `cases/heldout/` | 14 labeled held-out cases. HO-01..HO-13 were committed before any prompt work and never used for tuning. HO-03 was relabeled and HO-14 added on 2026-12-16, after the one eval run (see `eval/README.md`). |

## Case shape

Each case has `claim`, `remit` and `record` sections. Every fact is a field with a stable id (for example
`rec.conservative_care`), a `label`, a `value` and `documented: true/false`, plus a `source` document and date
where one exists. Durations are never stored: code computes them from start and end dates.

## Labels

- `expected_action`: `correct`, `gather` or `appeal`.
- `expected_criterion_id`: the policy chunk (or code rule) the decision turns on, or `null` when no policy applies (the unknown-code trap).
- `expected_field_ids`: the record fields that decision must cite.

Scoring (planned): the action matches; evidence counts as cited when the model's cited ids include the expected
criterion id and every expected field id. Extra citations are allowed.

Held-out spread: 4 appeal, 7 gather, 3 correct. Traps: HO-09 (unknown reason code), HO-12 (CO-16/MA130, no appeal
rights), HO-10 (looks like a medical-necessity appeal but is a coding error), HO-03 (pain onset taken from a note
dated before it), HO-14 (exactly 28 days).
