import type { DayUsage } from "./types";

const MONTHS_BACK = 12;

export function currentMonth(now = new Date()): string {
  return now.toISOString().slice(0, 7);
}

export function addMonths(month: string, count: number): string {
  const date = new Date(`${month}-01T00:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + count);
  return currentMonth(date);
}

/** The month from the address. Anything unusual, too old or in the future means this month. */
export function monthToShow(value: string | undefined, current = currentMonth()): string {
  if (!value || !/^\d{4}-(0[1-9]|1[0-2])$/.test(value)) return current;
  return value >= addMonths(current, -MONTHS_BACK) && value <= current ? value : current;
}

export function neighbors(month: string, current = currentMonth()) {
  return {
    previous: month > addMonths(current, -MONTHS_BACK) ? addMonths(month, -1) : undefined,
    next: month < current ? addMonths(month, 1) : undefined,
  };
}

/** The API lists only days with use. A chart needs all of them. */
export function everyDay(month: string, days: DayUsage[]): DayUsage[] {
  const used = new Map(days.map((day) => [day.day, day]));
  const last = new Date(`${addMonths(month, 1)}-01T00:00:00Z`);
  last.setUTCDate(0);
  return Array.from({ length: last.getUTCDate() }, (_, index) => {
    const day = `${month}-${String(index + 1).padStart(2, "0")}`;
    return (
      used.get(day) ?? {
        day,
        calls: 0,
        input_tokens: 0,
        output_tokens: 0,
        cost_usd: 0,
        unpriced_calls: 0,
      }
    );
  });
}
