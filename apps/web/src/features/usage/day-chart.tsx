"use client";

import { useState } from "react";
import { formatCost, formatCount, formatDay, formatTotal } from "./format";
import type { DayUsage } from "./types";

/**
 * One bar for each day of the month: its cost or, in a month without any, its AI calls.
 * The table next to it has the same numbers for people who cannot see or point at bars.
 */
export function DayChart({ days }: { days: DayUsage[] }) {
  const [pointed, setPointed] = useState<DayUsage>();
  const byCost = days.some(({ cost_usd }) => cost_usd > 0);
  const size = (day: DayUsage) => (byCost ? day.cost_usd : day.calls);
  const format = byCost ? formatCost : formatCount;
  const highest = days.reduce((most, day) => (size(day) > size(most) ? day : most));
  const shown = pointed ?? highest;

  return (
    <figure className="flex flex-col gap-3">
      <figcaption className="flex flex-wrap justify-between gap-x-6 gap-y-1 text-sm">
        <span className="font-medium">{byCost ? "Estimated cost per day" : "AI calls per day"}</span>
        <span className="text-muted">
          {pointed ? "" : "Highest: "}
          {formatDay(shown.day)}, {formatTotal(shown)}, {formatCount(shown.calls)}{" "}
          {shown.calls === 1 ? "call" : "calls"}
        </span>
      </figcaption>
      <div aria-hidden="true">
        <p className="pb-1 text-xs text-muted">{format(size(highest))}</p>
        <div
          className="flex h-40 border-t border-b border-t-border border-b-control"
          onPointerLeave={() => setPointed(undefined)}
        >
          {days.map((day) => (
            <div
              key={day.day}
              className={`flex min-w-0 flex-1 justify-center px-px ${
                pointed === day ? "bg-panel" : ""
              }`}
              onPointerEnter={() => setPointed(day)}
              onPointerDown={() => setPointed(day)}
            >
              <svg className="h-full w-full max-w-6 overflow-hidden">
                {/* Reaches below the edge, which cuts off the lower rounded corners. */}
                {size(day) > 0 && (
                  <rect
                    y={`${100 - barHeight(size(day), size(highest))}%`}
                    width="100%"
                    height="110%"
                    rx="4"
                    className="fill-accent"
                  />
                )}
              </svg>
            </div>
          ))}
        </div>
        <div className="flex pt-1 text-xs text-muted">
          {days.map(({ day }, index) => (
            <span key={day} className="flex w-0 flex-1 justify-center">
              {index % 7 === 0 ? index + 1 : ""}
            </span>
          ))}
        </div>
      </div>
    </figure>
  );
}

/** In percent. Even the smallest use stays visible. */
function barHeight(value: number, highest: number): number {
  return Math.max((value / highest) * 100, 2);
}
