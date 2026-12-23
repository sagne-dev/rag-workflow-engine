import Link from "next/link";
import { LocalTime } from "@/components/ui/local-time";
import { nameOf, type RunStatus, type RunSummary, STATUS_LABELS } from "./types";

export function statusClass(status: RunStatus): string {
  return status === "failed" || status === "unclear" ? "text-danger" : "text-foreground";
}

interface RunListProps {
  runs: RunSummary[];
  slug: string;
  userId: string;
}

export function RunList({ runs, slug, userId }: RunListProps) {
  return (
    <ul className="divide-y divide-border border-y border-border">
      {runs.map(({ id, title, status, requested_by, created_at }) => (
        <li key={id} className="flex flex-col gap-1 py-4">
          <Link
            href={`/o/${slug}/requests/${id}`}
            className="font-medium underline-offset-4 wrap-anywhere hover:underline"
          >
            {title}
          </Link>
          <p className="text-sm text-muted">
            <span className={statusClass(status)}>{STATUS_LABELS[status]}</span>
            {" · "}
            <LocalTime value={created_at} />
            {" · "}
            Requested by {nameOf(requested_by, userId)}
          </p>
        </li>
      ))}
    </ul>
  );
}
