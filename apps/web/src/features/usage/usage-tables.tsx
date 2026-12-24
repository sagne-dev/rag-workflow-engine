import type { ReactNode } from "react";
import { formatCount, formatDay, formatTotal } from "./format";
import { type DayUsage, describeOperation, type ModelUsage } from "./types";

export function ModelTable({ models }: { models: ModelUsage[] }) {
  return (
    <UsageTable
      label="Cost by type of use"
      first="Used for"
      rows={models.map((usage) => ({
        key: `${usage.operation} ${usage.provider} ${usage.model}`,
        name: (
          <>
            {describeOperation(usage.operation)}
            <span className="block text-sm break-words text-muted">{usage.model}</span>
          </>
        ),
        usage,
      }))}
    />
  );
}

export function DayTable({ days }: { days: DayUsage[] }) {
  return (
    <UsageTable
      label="Use per day"
      first="Day"
      rows={days.map((usage) => ({ key: usage.day, name: formatDay(usage.day), usage }))}
    />
  );
}

interface Row {
  key: string;
  name: ReactNode;
  usage: Pick<DayUsage, "calls" | "cost_usd" | "unpriced_calls">;
}

function UsageTable({ label, first, rows }: { label: string; first: string; rows: Row[] }) {
  return (
    <table aria-label={label} className="w-full border-y border-border text-left">
      <thead className="text-sm text-muted">
        <tr>
          <th scope="col" className="py-2 pr-4 font-normal">
            {first}
          </th>
          <th scope="col" className="py-2 pr-4 text-right font-normal">
            AI calls
          </th>
          <th scope="col" className="py-2 text-right font-normal">
            Estimated cost
          </th>
        </tr>
      </thead>
      <tbody className="tabular-nums">
        {rows.map(({ key, name, usage }) => (
          <tr key={key} className="border-t border-border align-top">
            <th scope="row" className="py-3 pr-4 font-normal">
              {name}
            </th>
            <td className="py-3 pr-4 text-right">{formatCount(usage.calls)}</td>
            <td className="py-3 text-right">{formatTotal(usage)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
