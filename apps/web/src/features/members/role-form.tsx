"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { Role } from "@/features/organizations/types";
import { useChange } from "@/lib/use-change";
import { changeRole } from "./actions";
import { RoleOptions } from "./role-options";
import type { Member } from "./types";

interface RoleFormProps {
  slug: string;
  member: Member;
  roles: readonly Role[];
}

export function RoleForm({ slug, member: { user_id, email, role }, roles }: RoleFormProps) {
  const [chosen, setChosen] = useState<Role>();
  const { run, error, pending } = useChange();
  const value = chosen ?? role;
  return (
    <form
      className="flex flex-wrap items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        run(
          () => changeRole(slug, user_id, value),
          () => setChosen(undefined),
        );
      }}
    >
      <select
        aria-label={`Role of ${email}`}
        className="min-h-10 rounded-md border border-control bg-background px-2 text-base sm:text-sm"
        value={value}
        onChange={(event) => setChosen(event.target.value as Role)}
      >
        <RoleOptions roles={roles} />
      </select>
      {value !== role && (
        <Button
          type="submit"
          variant="secondary"
          disabled={pending}
          aria-label={`Save role of ${email}`}
        >
          Save
        </Button>
      )}
      {error && (
        <span role="alert" className="text-sm text-danger">
          {error}
        </span>
      )}
    </form>
  );
}
