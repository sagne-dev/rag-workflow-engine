"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

const INTERVAL = 3_000;

/** Reloads the page's data while documents are being processed and the tab is visible. */
export function KeepCurrent() {
  const router = useRouter();
  useEffect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") router.refresh();
    }, INTERVAL);
    return () => clearInterval(timer);
  }, [router]);
  return null;
}
