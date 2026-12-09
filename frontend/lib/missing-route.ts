// Which requests should answer 404 before any page renders. The root loading.tsx
// starts streaming, which fixes the status at 200, so a page's own notFound() can
// only show the not-found UI under a 200; proxy.ts checks these first. Pure: the
// caller passes the intake gate (intakeEnabled) and the replay run ids.

export type RouteState = {
  intakeOn: boolean; // intakeEnabled(process.env): never on with CDH_REPLAY=1
  replay: boolean; // CDH_REPLAY=1: the replay file lists every run that exists
  runIds: ReadonlySet<string>;
};

const RUN_PATH = /^\/runs\/([^/]+)\/?$/;
const RUN_ID = /^[1-9][0-9]*$/; // the same check app/runs/[runId]/page.tsx makes

export function isMissingRoute(pathname: string, state: RouteState): boolean {
  if (pathname === "/intake" || pathname === "/intake/") return !state.intakeOn;
  const run = RUN_PATH.exec(pathname);
  if (!run) return false;
  if (!RUN_ID.test(run[1])) return true;
  // Only the replay build knows every run id; with the live API an unknown id is
  // left to the page (no fetching in Proxy).
  return state.replay && !state.runIds.has(run[1]);
}
