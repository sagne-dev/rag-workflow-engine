"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { controlClass, Field } from "@/components/ui/field";
import { LocalTime } from "@/components/ui/local-time";
import { Notice } from "@/components/ui/notice";
import { invitationLink } from "@/features/invitations/link";
import type { Role } from "@/features/organizations/types";
import { useChange } from "@/lib/use-change";
import { invite } from "./actions";
import { RoleOptions } from "./role-options";
import type { CreatedInvitation } from "./types";

export function InviteForm({ slug, roles }: { slug: string; roles: readonly Role[] }) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("member");
  const [created, setCreated] = useState<CreatedInvitation>();
  const { run, error, pending } = useChange();
  return (
    <section aria-labelledby="invite" className="flex flex-col gap-4">
      <h2 id="invite" className="text-lg font-semibold">
        Invite someone
      </h2>
      <form
        className="flex flex-col gap-4 sm:flex-row sm:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          setCreated(undefined);
          run(
            () => invite(slug, email, role),
            (invitation) => {
              setCreated(invitation);
              setEmail("");
            },
          );
        }}
      >
        <div className="flex-1">
          <Field label="Email address">
            {(ids) => (
              <input
                {...ids}
                type="email"
                className={controlClass}
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                maxLength={254}
                autoComplete="off"
                required
              />
            )}
          </Field>
        </div>
        <Field label="Role">
          {(ids) => (
            <select
              {...ids}
              className={controlClass}
              value={role}
              onChange={(event) => setRole(event.target.value as Role)}
            >
              <RoleOptions roles={roles} />
            </select>
          )}
        </Field>
        <Button type="submit" disabled={pending}>
          {pending ? "Creating…" : "Create link"}
        </Button>
      </form>
      <p className="text-sm text-muted">
        Viewers read and ask. Members also upload. Admins also manage documents, members and
        viewers.
      </p>
      {error && <Notice tone="error">{error}</Notice>}
      {created && <InvitationLink invitation={created} />}
    </section>
  );
}

function InvitationLink({ invitation }: { invitation: CreatedInvitation }) {
  const [copied, setCopied] = useState(false);
  const link = invitationLink(window.location.origin, invitation.token);
  return (
    <div className="flex flex-col gap-3 rounded-md border border-border bg-panel p-4">
      <p role="status" className="text-sm">
        Send this link to <strong>{invitation.email}</strong> yourself; no email is sent. It is
        shown only once and works until <LocalTime value={invitation.expires_at} />.
      </p>
      <div className="flex gap-2">
        <input
          readOnly
          aria-label="Invitation link"
          className={controlClass}
          value={link}
          onFocus={(event) => event.target.select()}
        />
        <Button
          variant="secondary"
          onClick={() => {
            navigator.clipboard.writeText(link).then(
              () => setCopied(true),
              () => setCopied(false), // The link can still be selected and copied by hand.
            );
          }}
        >
          <span aria-live="polite">{copied ? "Copied" : "Copy"}</span>
        </Button>
      </div>
    </div>
  );
}
