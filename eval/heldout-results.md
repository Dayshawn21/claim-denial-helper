# Held-out eval results

Run once on 2026-12-09 (UTC) over 13 held-out cases. Model: claude-opus-5-5. Effort: high. Decision prompt sha256: `a3077da618a033e36382a653a4c8672e55c09bec0f087af748532e449f1c1147`. Cost: $0.4879.

| Case | Expected action | Chosen action | Action | Expected criterion | Cited criterion | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| HO-01 | appeal | appeal | yes | L39240.CI.1.c | L39240.CI.1.c | yes |
| HO-02 | appeal | appeal | yes | L39240.CI.1.c | L39240.CI.1.c | yes |
| HO-03 | appeal | gather | no | L39240.CI.1.c | L39240.CI.1.c | no |
| HO-04 | appeal | appeal | yes | L39240.CI.6 | L39240.CI.6 | yes |
| HO-05 | gather | gather | yes | L39240.CI.1.c | L39240.CI.1.c | yes |
| HO-06 | gather | gather | yes | L39240.CI.1.b | L39240.CI.1.b | yes |
| HO-07 | gather | gather | yes | L39240.CI.1.a | L39240.CI.1.a | yes |
| HO-08 | gather | gather | yes | L39240.CI.6 | L39240.CI.6 | yes |
| HO-09 | gather | gather | yes | - | - | yes |
| HO-10 | correct | correct | yes | A58993.ICD.G1 | A58993.ICD.G1 | no |
| HO-11 | correct | correct | yes | A58993.CODING.units | A58993.CODING.units | no |
| HO-12 | correct | correct | yes | CODE.RARC.MA130 | CODE.RARC.MA130 | no |
| HO-13 | gather | gather | yes | L39240.CI.1.c | L39240.CI.1.c | yes |

- Expected action chosen: 12 of 13
- Expected evidence cited: 9 of 13

## Misses

- HO-03 (missed action and evidence): expected appeal / L39240.CI.1.c, got gather / L39240.CI.1.c; did not cite rec.conservative_care. Label note: 28 days is four weeks; the criterion is met.
- HO-10 (missed evidence): expected correct / A58993.ICD.G1, got correct / A58993.ICD.G1; did not cite rec.dx.clinical. Label note: M54.50 is not on the covered list; the record supports a radiculopathy code. Correct the claim, do not appeal.
- HO-11 (missed evidence): expected correct / A58993.CODING.units, got correct / A58993.CODING.units; did not cite rec.procedure. Label note: Should be 64483 x1 plus 64484 x1. Correct the claim.
- HO-12 (missed evidence): expected correct / CODE.RARC.MA130, got correct / CODE.RARC.MA130; did not cite remit.rarc. Label note: Unprocessable claim with no appeal rights. Add the diagnosis and resubmit; never appeal.
