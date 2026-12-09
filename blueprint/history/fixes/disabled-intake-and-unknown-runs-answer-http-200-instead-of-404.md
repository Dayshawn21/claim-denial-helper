# Fix: Disabled intake and unknown runs answer HTTP 200 instead of 404

**Type:** Fix
**Status:** verified
**Branch:** `fix/disabled-intake-and-unknown-runs-answer-http-200-instead-of-404`

> Frontend only. It doesn't touch the files changed by PR #22 or #23, so this branch
> starts from `master` and can merge in any order.

## The problem

- Measured on the `CDH_REPLAY=1` production build (`next start`):
  - `/intake` answers **200** with the not-found UI.
  - `/runs/999999` answers **200** with the not-found UI.
  - A path with no route, such as `/nope`, answers **404**.
  So two URLs that should not exist look like real pages to anything that reads
  the status: a link checker, a crawler, or a reviewer running `curl`.
- **Cause.** The root `app/loading.tsx` (and `app/runs/[runId]/loading.tsx`) wraps
  every page in a Suspense boundary. Rendering that fallback starts streaming, and
  streaming fixes the status at 200 before the page runs. So the page's `notFound()`
  (`frontend/app/intake/page.tsx:10`, `frontend/app/runs/[runId]/page.tsx`) can
  only render the not-found UI under a 200. The installed Next.js 16.5 docs
  describe exactly this (`node_modules/next/dist/docs/app/api-reference/file-conventions/loading.md`,
  "Status codes"). Their recommended fix is to "check the slug in Proxy" before
  streaming starts.

## The fix

1. **A pure decision function** in `frontend/lib/missing-route.ts`:
   `isMissingRoute(pathname, env, runIds)` returns true when the request should be a
   404:
   - `/intake` when `intakeEnabled(env)` is false. This reuses the existing gate, so
     it is always off with `CDH_REPLAY=1`.
   - `/runs/<id>` when `<id>` is not a positive integer, using the same
     `^[1-9][0-9]*$` the page already checks.
   - In the replay build only (`env.CDH_REPLAY === "1"`), `/runs/<id>` when `<id>`
     is not a run in the replay file (`runIds`).
   - Nothing else.
2. **`frontend/proxy.ts`** (Next 16's renamed middleware, Node.js runtime by
   default). Its matcher covers `/intake` and `/runs/:id`. When
   `isMissingRoute(...)` is true, it rewrites the request to a path with no route,
   so Next.js answers **404 with the app's own not-found page**. The proxy reads
   the replay run ids from `@/data/replay.json`, an own-key lookup with no
   fetching. It reads env at request time, the same way `lib/api.ts` does. The
   pages keep their own `notFound()` checks as a second line.
3. **Out of scope**
   - With the live API (local dev), an unknown but well-formed run id stays a
     soft 404 (200 plus the not-found UI and `noindex`). The proxy can't know
     which ids exist without calling the API, and the docs say not to fetch in
     Proxy. This only applies to local dev.
   - F-57 (the backend `POST /intake` 422-vs-404 issue) is a different layer and
     stays open.
   - The loading screens stay as they are (F-49's decision).

Must not break:
- `/`, `/runs` and every saved run page answer 200 in the replay build;
- `/intake` still works locally with `CDH_LOCAL_INTAKE=1` and no replay flag;
- the intake server action's own gate stays;
- `npm --prefix frontend test`, lint, and both builds (API mode and
  `CDH_REPLAY=1`) pass.

## Build steps

1. **Decision function and tests.** Write `lib/missing-route.ts` and
   `lib/missing-route.test.mjs`. The tests cover:
   - intake off → missing, intake on → not missing, intake with replay → missing;
   - a malformed run id → missing;
   - in replay mode, a known id → not missing and an unknown id → missing;
   - without replay, an unknown well-formed id → not missing;
   - `/`, `/runs` and `/runs/28/extra` → not missing.
   - **Done when** `npm --prefix frontend test` passes.
2. **Proxy.** Add `frontend/proxy.ts` with the matcher and the rewrite.
   - **Done when** lint passes, both builds pass, and on the `CDH_REPLAY=1` build:
     - `curl` gives 404 for `/intake`, `/runs/999999` and `/runs/abc`;
     - it gives 200 for `/`, `/runs`, `/runs/28` and `/runs/1`;
     - the 404 pages show the app's not-found UI.

## Verify

- `.venv/Scripts/python -m pytest`, `npm --prefix frontend test`,
  `npm --prefix frontend run lint`, `npm --prefix frontend run build`, and
  `CDH_REPLAY=1 npm --prefix frontend run build`.
- On the replay build, run the `curl` status checks from step 2 and open one 404
  page in the browser.
- Run `.venv/Scripts/python .claude/skills/narrate/assemble.py --check-stale` and
  refresh what it lists.

<!-- blueprint:completion {"schemaVersion":2,"specBytes":4464,"specSha256":"fe6cf08c60e6cad663b5c6e8ffec3b6ed221b58dae57a370b87c77fd07954f24","branch":"refs/heads/fix/disabled-intake-and-unknown-runs-answer-http-200-instead-of-404","head":"3e5671e37bc8b93b350b642156229b16d69af602","baseRef":"refs/heads/master","baseCommit":"3e5671e37bc8b93b350b642156229b16d69af602","sourceTree":"a10c3f99fc95da042ac595823cd50e26e9782121","landing":"pull-request","absentOptional":[]} -->

## Implementation note

`isMissingRoute(pathname, { intakeOn, replay, runIds })` takes the intake gate result rather than calling `intakeEnabled` itself. The test runner (Node type stripping) cannot load one `lib/` module from another without `.ts` import extensions, and no `lib/` module does so today. `proxy.ts` passes `intakeEnabled(process.env)`, so the behavior is the one the spec describes.

## Try it now

1. Set `CDH_REPLAY=1`, then run `npm --prefix frontend run build` and `npm --prefix frontend run start`.
2. Run `curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/intake`. It prints `404`. Do the same for `/runs/999999` and `/runs/abc` (both 404), and for `/runs/28` (200).
3. Open http://localhost:3000/runs/999999 in a browser. You see the not-found page.
