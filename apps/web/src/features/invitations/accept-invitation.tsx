"use client";

import { useRouter } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { Button, buttonClass } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { useChange } from "@/lib/use-change";
import { acceptInvitation } from "./actions";
import { forgetInvitation, readInvitation, rememberInvitation } from "./link";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

/** `email` is that of the signed-in user, if any. */
export function AcceptInvitation({ email }: { email?: string }) {
  const router = useRouter();
  // Undefined on the server, which never sees the secret.
  const token = useSyncExternalStore(subscribe, readInvitation, () => undefined);
  const { run, error, pending } = useChange();
  useEffect(rememberInvitation, [token]);

  if (token === undefined) return <p className="text-muted">Reading the invitation…</p>;
  if (token === null) {
    return (
      <Notice tone="error">
        This link is incomplete. Copy the whole link, including everything after the # sign.
      </Notice>
    );
  }
  if (!email) {
    return (
      <>
        <p className="text-muted">Sign in with the email address that was invited.</p>
        <a href="/auth/sign-in?return_to=/invite" className={`${buttonClass()} self-start`}>
          Sign in to continue
        </a>
      </>
    );
  }
  return (
    <>
      <p className="text-muted">
        You are signed in as <strong className="text-foreground">{email}</strong>. The invitation
        must be for this address.
      </p>
      {error && <Notice tone="error">{error}</Notice>}
      <div>
        <Button
          disabled={pending}
          onClick={() =>
            run(
              () => acceptInvitation(token),
              (slug) => {
                forgetInvitation();
                router.push(`/o/${slug}/chat`);
              },
            )
          }
        >
          {pending ? "Joining…" : "Accept invitation"}
        </Button>
      </div>
    </>
  );
}
