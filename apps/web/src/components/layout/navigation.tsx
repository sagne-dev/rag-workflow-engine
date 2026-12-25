"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

interface NavigationLink {
  href: string;
  label: string;
  /** How many things there wait for the user. */
  waiting?: number;
}

export function Navigation({ links }: { links: NavigationLink[] }) {
  const path = usePathname();
  const menu = useRef<HTMLElement>(null);

  // Small screens show only a part of the menu: keep the current page in the middle of it.
  useEffect(() => {
    const element = menu.current;
    if (!element) return;
    // Also runs once at the start, and again when a phone is turned.
    const observer = new ResizeObserver(() => {
      const current = element.querySelector<HTMLElement>("[aria-current]");
      if (!current) return;
      const outer = element.getBoundingClientRect();
      const inner = current.getBoundingClientRect();
      // Unlike scrollIntoView, this never moves the page itself.
      element.scrollLeft += inner.left - outer.left - (outer.width - inner.width) / 2;
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [path]);

  return (
    <nav ref={menu} aria-label="Main" className="-mx-1 flex gap-1 overflow-x-auto">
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
