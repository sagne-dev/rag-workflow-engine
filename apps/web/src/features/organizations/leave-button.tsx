"use client";

import { ConfirmButton } from "@/components/ui/confirm-button";
import { leaveOrganization } from "./actions";

export function LeaveButton({ slug, name }: { slug: string; name: string }) {
  return (
    <ConfirmButton
      label="Leave organization"
      question={`Leave “${name}”?`}
      variant="danger"
      onConfirm={() => leaveOrganization(slug)}
    >
      You lose access to its documents and to your conversations about them. Coming back needs a new
      invitation.
    </ConfirmButton>
  );
}
