"use client";

import { ConfirmButton } from "@/components/ui/confirm-button";
import { removeIntegration } from "./actions";
import { ReplaceTokenForm } from "./replace-token-form";
import { describeDestination, type Integration } from "./types";

export function ConnectionList({ slug, items }: { slug: string; items: Integration[] }) {
  if (items.length === 0) {
    return <p className="text-sm text-muted">Nothing is connected yet.</p>;
  }
  return (
    <ul aria-label="Connections" className="divide-y divide-border border-y border-border">
      {items.map((item) => {
        const name = describeDestination(item);
        return (
          <li key={item.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3">
            <p className="min-w-0 flex-1 basis-48 text-sm font-medium wrap-anywhere">{name}</p>
            <ConfirmButton
              label="Remove"
              describedAs={`Remove ${name}`}
              question={`Remove “${name}”?`}
              onConfirm={() => removeIntegration(slug, item.id)}
            >
              Actions that use it are switched off, and requests that were not sent yet will fail.
              Tickets that already exist stay where they are.
            </ConfirmButton>
            {item.provider === "github" && (
              <ReplaceTokenForm slug={slug} id={item.id} target={item.target} />
            )}
          </li>
        );
      })}
    </ul>
  );
}
