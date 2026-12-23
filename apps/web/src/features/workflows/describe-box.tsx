"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { controlClass, Field } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { useChange } from "@/lib/use-change";
import { draftProblem } from "./actions";
import type { ReportProblem } from "./types";

interface DescribeBoxProps {
  slug: string;
  /** Whether the form below already contains something that would be replaced. */
  replaces: boolean;
  onFilled: (form: ReportProblem) => void;
}

/** Lets AI fill in the form. It never sends anything. */
export function DescribeBox({ slug, replaces, onFilled }: DescribeBoxProps) {
  const [text, setText] = useState("");
  const [filled, setFilled] = useState(false);
  const { run, error, pending } = useChange();
  return (
    <form
      aria-label="Fill in with AI"
      className="flex flex-col gap-4 rounded-md border border-border bg-panel p-4"
      onSubmit={(event) => {
        event.preventDefault();
        setFilled(false);
        run(
          () => draftProblem(slug, text),
          (form) => {
            setFilled(true);
            onFilled(form);
          },
        );
      }}
    >
      <Field
        label="In your own words (optional)"
        hint="AI fills in the form below from this text. It does not see your documents, and only you can send the form."
      >
        {(ids) => (
          <textarea
            {...ids}
            className={controlClass}
            rows={3}
            value={text}
            onChange={(event) => setText(event.target.value)}
            maxLength={10_000}
            required
          />
        )}
      </Field>
      {error && <Notice tone="error">{error}</Notice>}
      {filled && <Notice tone="info">The form is filled in. Check every field before you send it.</Notice>}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button type="submit" variant="secondary" disabled={pending}>
          {pending ? "Filling in…" : "Fill in the form"}
        </Button>
        {replaces && <p className="text-sm text-muted">This replaces what is in the form.</p>}
      </div>
    </form>
  );
}
