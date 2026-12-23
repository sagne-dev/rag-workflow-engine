"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { controlClass, Field } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { describeDestination, type Integration } from "@/features/integrations/types";
import { useChange } from "@/lib/use-change";
import { updateAction } from "./actions";
import type { ActionSettings, WorkflowAction } from "./types";

interface ActionSettingsFormProps {
  slug: string;
  action: WorkflowAction;
  connections: Integration[];
  maySetApprovers: boolean;
}

export function ActionSettingsForm({
  slug,
  action,
  connections,
  maySetApprovers,
}: ActionSettingsFormProps) {
  const [changes, setChanges] = useState<ActionSettings>({});
  const [saved, setSaved] = useState(false);
  const { run, error, pending } = useChange();
  const values = { ...action, ...changes };
  const change = (part: ActionSettings) => {
    setChanges((before) => ({ ...before, ...part }));
    setSaved(false);
  };
  return (
    <form
      aria-label={action.name}
      className="flex flex-col items-start gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        run(
          () => updateAction(slug, action.key, changes),
          () => {
            setChanges({});
            setSaved(true);
          },
        );
      }}
    >
      <div className="w-full">
        <Field label={`“${action.name}” leads to`}>
          {(ids) => (
            <select
              {...ids}
              className={controlClass}
              value={values.integration_id ?? ""}
              onChange={(event) => change({ integration_id: event.target.value || null })}
            >
              <option value="">Nowhere (switched off)</option>
              {connections.map((connection) => (
                <option key={connection.id} value={connection.id}>
                  {describeDestination(connection)}
                </option>
              ))}
            </select>
          )}
        </Field>
      </div>
      {maySetApprovers && (
        <>
          <Checkbox
            label="Admins may approve too"
            hint="Otherwise only owners approve. Nobody approves their own requests."
            checked={values.admins_can_approve}
            onChange={(admins_can_approve) => change({ admins_can_approve })}
          />
          <Checkbox
            label="Requests need approval"
            hint="Can be switched off only while you are the only member."
            checked={values.approval_required}
            onChange={(approval_required) => change({ approval_required })}
          />
        </>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="info">The settings are saved.</Notice>}
      <Button type="submit" disabled={pending || Object.keys(changes).length === 0}>
        Save action
      </Button>
    </form>
  );
}

interface CheckboxProps {
  label: string;
  hint: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}

function Checkbox({ label, hint, checked, onChange }: CheckboxProps) {
  return (
    <label className="flex items-start gap-3 text-sm">
      <input
        type="checkbox"
        className="mt-0.5 size-4 shrink-0 accent-accent"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span>
        <span className="font-medium">{label}</span>
        <span className="block text-muted">{hint}</span>
      </span>
    </label>
  );
}
