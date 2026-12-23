"use client";

import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto flex max-w-xl flex-col items-start gap-4 px-6 py-16">
      <h1 className="text-2xl font-semibold">This page could not be loaded</h1>
      <p className="text-muted">
        The service may be unavailable for a moment. Your documents and conversations are safe.
      </p>
      <Button onClick={reset}>Try again</Button>
      <Link href="/status" className="text-sm text-accent underline underline-offset-4">
        Check the system status
      </Link>
    </main>
  );
}
