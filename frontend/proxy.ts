import { NextResponse, type NextRequest } from "next/server";

import replayFile from "@/data/replay.json";
import { intakeEnabled } from "@/lib/intake";
import { isMissingRoute } from "@/lib/missing-route";

// Answers 404 for a disabled /intake and for runs that do not exist before any page
// renders: the root loading.tsx starts streaming, which would fix the status at 200.
// The pages keep their own notFound() checks.

const RUN_IDS: ReadonlySet<string> = new Set(Object.keys(replayFile.run));
// No page or file is served here, so Next.js answers it with the app's not-found
// page and a 404.
const NO_ROUTE = "/_not-a-route";

export function proxy(request: NextRequest) {
  const missing = isMissingRoute(request.nextUrl.pathname, {
    intakeOn: intakeEnabled(process.env), // read per request, like lib/api.ts
    replay: process.env.CDH_REPLAY === "1",
    runIds: RUN_IDS,
  });
  if (missing) return NextResponse.rewrite(new URL(NO_ROUTE, request.url));
}

export const config = {
  matcher: ["/intake", "/runs/:id"],
};
