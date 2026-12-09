import { notFound } from "next/navigation";
import { connection } from "next/server";
import { intakeEnabled } from "@/lib/intake";
import IntakeForm from "./intake-form";

export const metadata = { title: "Local intake - Claim Denial Helper" };

export default async function IntakePage() {
  await connection(); // read the flag per request, never at build time
  if (!intakeEnabled(process.env)) notFound();
  return (
    <>
      <div className="page-head">
        <p className="label">Local only &middot; live generation</p>
        <h1>Local intake</h1>
      </div>
      <div className="intake-notes">
        <p className="notice">
          Local only. Paste synthetic data only - no real patient information.
        </p>
        <p className="notice">
          Each run makes one live model call that costs money and counts against the daily
          spend cap.
        </p>
      </div>
      <IntakeForm />
    </>
  );
}
