"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { controlClass, Field } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { useChange } from "@/lib/use-change";
import { renameOrganization } from "./actions";

export function RenameForm({ slug, name }: { slug: string; name: string }) {
  const [value, setValue] = useState(name);
  const [saved, setSaved] = useState(false);
  const { run, error, pending } = useChange();
  return (
    <form
      className="flex flex-col items-start gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        setSaved(false);
        run(
          () => renameOrganization(slug, value),
          () => setSaved(true),
        );
      }}
    >
      <div className="w-full">
        <Field label="Name">
          {(ids) => (
            <input
              {...ids}
              className={controlClass}
              value={value}
              onChange={(event) => {
                setValue(event.target.value);
                setSaved(false);
              }}
              maxLength={120}
              autoComplete="off"
              required
            />
          )}
        </Field>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="info">The new name is saved.</Notice>}
      <Button type="submit" disabled={pending || value.trim() === name}>
        Save name
      </Button>
    </form>
  );
}
