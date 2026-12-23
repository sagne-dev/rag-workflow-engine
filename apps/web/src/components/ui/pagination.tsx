import Link from "next/link";

interface PaginationProps {
  page: number;
  perPage: number;
  total: number;
  href: (page: number) => string;
}

export function Pagination({ page, perPage, total, href }: PaginationProps) {
  const last = Math.max(1, Math.ceil(total / perPage));
  if (last === 1) return null;
  const link = "text-accent underline underline-offset-4";
  return (
    <nav aria-label="Pages" className="flex items-center gap-4 text-sm">
      {page > 1 && (
        <Link href={href(page - 1)} className={link}>
          Previous
        </Link>
      )}
      <span className="text-muted">
        Page {page} of {last}
      </span>
      {page < last && (
        <Link href={href(page + 1)} className={link}>
          Next
        </Link>
      )}
    </nav>
  );
}
