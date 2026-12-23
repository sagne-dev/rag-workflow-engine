"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

interface NavigationLink {
  href: string;
  label: string;
  /** How many things there wait for the user. */
  waiting?: number;
}

export function Navigation({ links }: { links: NavigationLink[] }) {
  const path = usePathname();
  return (
    <nav aria-label="Main" className="-mx-1 flex gap-1 overflow-x-auto">
      {links.map(({ href, label, waiting = 0 }) => {
        const current = path === href || path.startsWith(`${href}/`);
        return (
          <Link
            key={href}
            href={href}
            aria-current={current ? "page" : undefined}
            className={`border-b-2 px-3 py-2.5 text-sm ${
              current
                ? "border-foreground font-medium"
                : "border-transparent text-muted hover:text-foreground"
            }`}
          >
            {label}
            {waiting > 0 && (
              <span className="ml-2 rounded-full bg-foreground px-2 py-0.5 text-xs font-medium text-background">
                {waiting}
                <span className="sr-only"> waiting for you</span>
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}
