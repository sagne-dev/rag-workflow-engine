"use client";

import { ConfirmButton } from "@/components/ui/confirm-button";
import { cancelInvitation, removeMember } from "./actions";

interface RemoveButtonProps {
  slug: string;
  id: string;
  email: string;
}

export function RemoveMemberButton({ slug, id, email }: RemoveButtonProps) {
  return (
    <ConfirmButton
      label="Remove"
      describedAs={`Remove ${email}`}
      question={`Remove ${email}?`}
      onConfirm={() => removeMember(slug, id)}
    >
      They lose access at once. Documents they uploaded stay.
    </ConfirmButton>
  );
}

export function CancelInvitationButton({ slug, id, email }: RemoveButtonProps) {
  return (
    <ConfirmButton
      label="Cancel invitation"
      describedAs={`Cancel invitation of ${email}`}
      question={`Cancel the invitation of ${email}?`}
      onConfirm={() => cancelInvitation(slug, id)}
    >
      The link stops working. You can invite this person again.
    </ConfirmButton>
  );
}
