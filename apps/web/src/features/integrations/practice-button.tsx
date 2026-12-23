"use client";

import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { useChange } from "@/lib/use-change";
import { connectPractice } from "./actions";

/** Only offered on installations for development and tests. */
export function PracticeButton({ slug }: { slug: string }) {
  const { run, error, pending } = useChange();
  return (
    <div className="flex flex-col items-start gap-3">
      <Button variant="secondary" disabled={pending} onClick={() => run(() => connectPractice(slug))}>
        Add practice connection
      </Button>
      <p className="text-sm text-muted">For trying things out. It sends nothing.</p>
      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}
