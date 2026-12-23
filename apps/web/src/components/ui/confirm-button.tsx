"use client";

import { type ReactNode, useId, useRef } from "react";
import { Button, type ButtonVariant } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import type { ActionResult } from "@/lib/api-client/for-action";
import { useChange } from "@/lib/use-change";

interface ConfirmButtonProps {
  /** Also the text of the button that confirms, so people see what they agree to. */
  label: string;
  /** For screen readers, when a page has several buttons with the same label. */
  describedAs?: string;
  question: string;
  children: ReactNode;
  variant?: ButtonVariant;
  onConfirm: () => Promise<ActionResult>;
  onDone?: () => void;
}

/** A button for changes that cannot be undone. Asks before doing anything. */
export function ConfirmButton({
  label,
  describedAs,
  question,
  children,
  variant = "quiet",
  onConfirm,
  onDone,
}: ConfirmButtonProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const { run, error, pending } = useChange();
  return (
    <>
      <Button variant={variant} aria-label={describedAs} onClick={() => dialog.current?.showModal()}>
        {label}
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby={titleId}
        className="m-auto w-[calc(100%-2rem)] max-w-md rounded-lg border border-border bg-background p-6 text-left text-foreground backdrop:bg-black/50"
      >
        <div className="flex flex-col gap-4">
          <h2 id={titleId} className="text-lg font-semibold wrap-break-word">
            {question}
          </h2>
          <div className="text-sm text-muted">{children}</div>
          {error && <Notice tone="error">{error}</Notice>}
          <div className="flex justify-end gap-3">
            <Button variant="secondary" onClick={() => dialog.current?.close()}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={pending}
              onClick={() =>
                run(onConfirm, () => {
                  dialog.current?.close();
                  onDone?.();
                })
              }
            >
              {label}
            </Button>
          </div>
        </div>
      </dialog>
    </>
  );
}
