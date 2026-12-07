// The three recommended actions and the copy colour each one prints on:
// white for correct, canary for gather, pink for appeal.

export const ACTIONS = ["correct", "gather", "appeal"] as const;

export const ACTION_LABEL: Record<string, string> = {
  correct: "Correct the claim",
  gather: "Gather documentation",
  appeal: "Appeal",
};

export function isAction(value: string | null | undefined): value is (typeof ACTIONS)[number] {
  return (ACTIONS as readonly string[]).includes(value ?? "");
}

export function ActionChip({ action, fallback }: { action: string | null; fallback?: string }) {
  if (isAction(action)) {
    return <span className={`chip copy-${action}`}>{ACTION_LABEL[action]}</span>;
  }
  const text = action ?? fallback;
  return (
    <span className="chip chip-none">
      {!text || text === "no_decision" ? "No decision" : text.replace(/_/g, " ")}
    </span>
  );
}
