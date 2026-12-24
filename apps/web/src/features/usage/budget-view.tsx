import { Notice } from "@/components/ui/notice";
import { formatCost, formatDay } from "./format";
import type { UsageSummary } from "./types";

const NEARLY_USED = 0.8;

export function BudgetView({ usage }: { usage: UsageSummary }) {
  const { spent_usd: spent, budget_usd: budget } = usage;
  const share = budget > 0 ? Math.min(spent / budget, 1) : 1;
  const resets = formatDay(usage.resets_at.slice(0, 10));
  return (
    <div className="flex flex-col gap-3">
      <p>
        <span className="text-3xl font-semibold">{formatCost(spent)}</span>{" "}
        <span className="text-muted">of {formatCost(budget)} used this month</span>
      </p>
      {budget > 0 && (
        <svg aria-hidden="true" className="h-2 w-full overflow-hidden rounded-full bg-border">
          <rect
            width={`${share * 100}%`}
            height="100%"
            className={share < NEARLY_USED ? "fill-accent" : "fill-danger"}
          />
        </svg>
      )}
      {budget === 0 ? (
        <Notice tone="info">
          This organization has no AI budget yet. Until the operator of this service sets one,
          nobody can ask questions, search, or add documents.
        </Notice>
      ) : share === 1 ? (
        <Notice tone="info">
          The budget is used up. Questions, searches, AI form filling, and new documents work
          again on {resets}, or as soon as the operator of this service raises the budget.
          Existing documents, conversations, and requests stay available.
        </Notice>
      ) : (
        <p className="text-sm text-muted">
          {share >= NEARLY_USED && (
            <strong className="font-medium text-foreground">Nearly used up. </strong>
          )}
          {formatCost(budget - spent)} left until {resets}.
        </p>
      )}
    </div>
  );
}
