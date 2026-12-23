"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { controlClass, Field } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { useChange } from "@/lib/use-change";
import { createOrganization } from "./actions";
import { suggestSlug } from "./suggest-slug";

export function CreateOrganizationForm() {
  const [name, setName] = useState("");
  const [ownSlug, setOwnSlug] = useState<string>();
  const { run, error, pending } = useChange();
  const slug = ownSlug ?? suggestSlug(name);
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        run(() => createOrganization(name, slug));
      }}
    >
      <Field label="Name">
        {(ids) => (
          <input
            {...ids}
            className={controlClass}
            value={name}
            onChange={(event) => setName(event.target.value)}
            maxLength={120}
            autoComplete="organization"
            required
          />
        )}
      </Field>
      <Field
        label="Web address"
        hint="3 to 50 lowercase letters, digits and single hyphens. It cannot be changed later."
      >
        {(ids) => (
          <input
            {...ids}
            className={controlClass}
            value={slug}
            onChange={(event) => setOwnSlug(event.target.value)}
            minLength={3}
            maxLength={50}
            pattern="[a-z0-9]+(-[a-z0-9]+)*"
            autoComplete="off"
            required
          />
        )}
      </Field>
      {error && <Notice tone="error">{error}</Notice>}
      <Button type="submit" disabled={pending}>
        {pending ? "Creating…" : "Create organization"}
      </Button>
    </form>
  );
}
