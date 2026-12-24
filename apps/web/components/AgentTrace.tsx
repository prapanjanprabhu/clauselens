import type { ToolStep } from "@/lib/types";

/** One real tool execution, as reported by the server. */
export default function AgentTrace({ step }: { step: ToolStep }) {
  return (
    <div data-tool className="my-1 flex gap-2 whitespace-normal rounded border border-line px-2 py-1 text-xs">
      <span className="shrink-0 text-muted">Round {step.round}</span>
      <span className="min-w-0 flex-1">{step.action}</span>
      <span className={`shrink-0 ${step.ok ? "text-muted" : "text-danger"}`}>{step.outcome}</span>
    </div>
  );
}
