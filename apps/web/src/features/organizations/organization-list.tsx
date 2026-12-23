import Link from "next/link";
import { type Organization, ROLE_LABELS } from "./types";

export function OrganizationList({ organizations }: { organizations: Organization[] }) {
  return (
    <ul className="divide-y divide-border border-y border-border">
      {organizations.map(({ id, name, slug, role }) => (
        <li key={id}>
          <Link
            href={`/o/${slug}/chat`}
            className="flex items-baseline justify-between gap-4 px-1 py-4 hover:bg-panel"
          >
            <span className="min-w-0 font-medium wrap-break-word">{name}</span>
            <span className="text-sm text-muted">{ROLE_LABELS[role]}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
