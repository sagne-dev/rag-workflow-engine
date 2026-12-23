"use client";

import { Button } from "@/components/ui/button";
import { useChange } from "@/lib/use-change";
import { reprocessDocument } from "./actions";

export function ReprocessButton({ slug, id, name }: { slug: string; id: string; name: string }) {
  const { run, error, pending } = useChange();
  return (
    <>
      <Button
        variant="quiet"
        aria-label={`Process again: ${name}`}
        disabled={pending}
        onClick={() => run(() => reprocessDocument(slug, id))}
      >
        Process again
      </Button>
      {error && (
        <span role="alert" className="text-sm text-danger">
          {error}
        </span>
      )}
    </>
  );
}
