import type { DayUsage } from "./types";

const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const numbers = new Intl.NumberFormat("en-US");

export function formatCost(usd: number): string {
  return usd > 0 && usd < 0.01 ? "under $0.01" : dollars.format(usd);
}

export function formatCount(count: number): string {
  return numbers.format(count);
}

/** A total that leaves out calls without a known price says so. */
export function formatTotal({
  cost_usd,
  unpriced_calls,
}: Pick<DayUsage, "cost_usd" | "unpriced_calls">): string {
  if (unpriced_calls === 0) return formatCost(cost_usd);
  return cost_usd > 0 ? `at least ${formatCost(cost_usd)}` : "unknown";
}

/** "2026-12-05" as "5 December". Days follow UTC, whatever the visitor's time zone. */
export function formatDay(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  });
}

export function formatMonth(month: string): string {
  return new Date(`${month}-01T00:00:00Z`).toLocaleDateString("en-GB", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}
