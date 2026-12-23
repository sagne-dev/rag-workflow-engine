"use client";

import { Button } from "@/components/ui/button";
import { ConfirmButton } from "@/components/ui/confirm-button";
import { Notice } from "@/components/ui/notice";
import { useChange } from "@/lib/use-change";
import { takeStep } from "./actions";
import type { Run } from "./types";

/** What the signed-in user can do with a request now, as told by the API. */
export function RunSteps({ slug, run: { id, allowed } }: { slug: string; run: Run }) {
  const { run, error, pending } = useChange();
  if (allowed.length === 0) return null;
  return (
    <div className="flex flex-col items-start gap-3">
      <div className="flex flex-wrap gap-3">
        {allowed.includes("approve") && (
          <Button disabled={pending} onClick={() => run(() => takeStep(slug, id, "approve"))}>
            Approve and send
          </Button>
        )}
        {allowed.includes("reject") && (
          <ConfirmButton
            label="Reject"
            variant="secondary"
            question="Reject this request?"
            onConfirm={() => takeStep(slug, id, "reject")}
          >
            Nothing is sent. This cannot be undone, but the same thing can be requested again.
          </ConfirmButton>
        )}
        {allowed.includes("cancel") && (
          <ConfirmButton
            label="Withdraw request"
            variant="secondary"
            question="Withdraw this request?"
            onConfirm={() => takeStep(slug, id, "cancel")}
          >
            Nothing is sent. You can make a new request at any time.
          </ConfirmButton>
        )}
        {allowed.includes("check") && (
          <ConfirmButton
            label="Check again"
            variant="secondary"
            question="Check again?"
            onConfirm={() => takeStep(slug, id, "check")}
          >
            The app looks for the ticket. If it finds none, it creates one, so look there yourself
            first if a second ticket would be a problem.
          </ConfirmButton>
        )}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}
