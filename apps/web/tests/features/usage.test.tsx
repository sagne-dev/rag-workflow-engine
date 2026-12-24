import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { BudgetView } from "@/features/usage/budget-view";
import { DayChart } from "@/features/usage/day-chart";
import { formatCost, formatTotal } from "@/features/usage/format";
import { everyDay, monthToShow, neighbors } from "@/features/usage/months";
import type { DayUsage, UsageSummary } from "@/features/usage/types";

afterEach(cleanup);

const day = (date: string, cost_usd: number, calls = 1): DayUsage => ({
  day: date,
  calls,
  input_tokens: 0,
  output_tokens: 0,
  cost_usd,
  unpriced_calls: 0,
});

const usage = (spent_usd: number, budget_usd: number): UsageSummary => ({
  month: "2026-12",
  resets_at: "2027-01-01T00:00:00Z",
  budget_usd,
  spent_usd,
  unpriced_calls: 0,
  days: [],
  models: [],
  storage: { used_bytes: 0, limit_bytes: 1, documents: 0, document_limit: 1 },
});

describe("amounts", () => {
  it("does not show a small cost as nothing", () => {
    expect(formatCost(0)).toBe("$0.00");
    expect(formatCost(0.004)).toBe("under $0.01");
    expect(formatCost(1234.5)).toBe("$1,234.50");
  });

  it("says when a price is missing", () => {
    expect(formatTotal({ cost_usd: 2, unpriced_calls: 1 })).toBe("at least $2.00");
    expect(formatTotal({ cost_usd: 0, unpriced_calls: 1 })).toBe("unknown");
  });
});

describe("months", () => {
  it("shows this month for anything unusual", () => {
    for (const value of [undefined, "", "2026-13", "2027-01", "2025-11", "x"]) {
      expect(monthToShow(value, "2026-12")).toBe("2026-12");
    }
    expect(monthToShow("2025-12", "2026-12")).toBe("2025-12");
  });

  it("leads across the turn of the year, but not into the future", () => {
    expect(neighbors("2026-01", "2026-02")).toEqual({ previous: "2025-12", next: "2026-02" });
    expect(neighbors("2026-02", "2026-02").next).toBeUndefined();
    expect(neighbors("2025-02", "2026-02").previous).toBeUndefined();
  });

  it("fills in days without use", () => {
    const days = everyDay("2028-02", [day("2028-02-29", 3)]);
    expect(days).toHaveLength(29);
    expect(days[0]).toMatchObject({ day: "2028-02-01", calls: 0 });
    expect(days[28]).toMatchObject({ day: "2028-02-29", cost_usd: 3 });
  });
});

describe("the chart", () => {
  it("names the highest day until another one is pointed at", () => {
    const days = everyDay("2026-12", [day("2026-12-03", 1.5, 7), day("2026-12-05", 4, 9)]);
    const { container } = render(<DayChart days={days} />);
    expect(screen.getByText(/Highest: 5 December, \$4\.00, 9 calls/)).toBeTruthy();
    fireEvent.pointerEnter(container.querySelectorAll("svg")[2]!.parentElement!);
    expect(screen.getByText(/^3 December, \$1\.50, 7 calls/)).toBeTruthy();
  });

  it("counts calls in a month that cost nothing", () => {
    render(<DayChart days={everyDay("2026-12", [day("2026-12-03", 0, 7)])} />);
    expect(screen.getByText("AI calls per day")).toBeTruthy();
  });
});

describe("the budget", () => {
  it.each([
    [1, 5, "$4.00 left until 1 January."],
    [4.5, 5, "Nearly used up."],
    [6, 5, "The budget is used up."],
    [0, 0, "has no AI budget yet"],
  ])("explains %d of %d dollars", (spent, budget, text) => {
    const { container } = render(<BudgetView usage={usage(spent, budget)} />);
    expect(container.textContent).toContain(text);
  });
});
