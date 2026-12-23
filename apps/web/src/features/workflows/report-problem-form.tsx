"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { controlClass, Field } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { useChange } from "@/lib/use-change";
import { submitRequest } from "./actions";
import { DescribeBox } from "./describe-box";
import { PRIORITIES, type Priority, type ReportProblem } from "./types";

const PRIORITY_LABELS: Record<Priority, string> = { low: "Low", normal: "Normal", high: "High" };

interface ReportProblemFormProps {
  slug: string;
  approvalRequired: boolean;
}

export function ReportProblemForm({ slug, approvalRequired }: ReportProblemFormProps) {
  const [form, setForm] = useState<ReportProblem>({ title: "", description: "", priority: "normal" });
  const [key] = useState(() => crypto.randomUUID());
  const { run, error, pending } = useChange();
  const change = (part: Partial<ReportProblem>) => setForm((before) => ({ ...before, ...part }));
  return (
    <div className="flex flex-col gap-8">
      <DescribeBox
        slug={slug}
        replaces={Boolean(form.title || form.description)}
        onFilled={setForm}
      />
      <form
        className="flex flex-col gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          run(() => submitRequest(slug, "report_problem", form, key));
        }}
      >
        <Field label="Title" hint="The problem in one short line.">
          {(ids) => (
            <input
              {...ids}
              className={controlClass}
              value={form.title}
              onChange={(event) => change({ title: event.target.value })}
              minLength={3}
              maxLength={120}
              autoComplete="off"
              required
            />
          )}
        </Field>
        <Field label="Description" hint="What happened, and what should have happened.">
          {(ids) => (
            <textarea
              {...ids}
              className={controlClass}
              rows={8}
              value={form.description}
              onChange={(event) => change({ description: event.target.value })}
              maxLength={5000}
              required
            />
          )}
        </Field>
        <Field label="Priority">
          {(ids) => (
            <select
              {...ids}
              className={controlClass}
              value={form.priority}
              onChange={(event) => change({ priority: event.target.value as Priority })}
            >
              {PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {PRIORITY_LABELS[priority]}
                </option>
              ))}
            </select>
          )}
        </Field>
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Button type="submit" disabled={pending}>
            {pending ? "Sending…" : approvalRequired ? "Ask for approval" : "Send"}
          </Button>
          <p className="text-sm text-muted">
            {approvalRequired
              ? "Nothing leaves this app until someone else approves it."
              : "It is sent at once, without approval."}
          </p>
        </div>
      </form>
    </div>
  );
}
