"use client";

import { ConfirmButton } from "@/components/ui/confirm-button";
import { deleteConversation } from "./actions";

export function DeleteConversationButton({ slug, id }: { slug: string; id: string }) {
  return (
    <ConfirmButton
      label="Delete conversation"
      question="Delete this conversation?"
      onConfirm={() => deleteConversation(slug, id)}
    >
      Every question and answer in it is erased. This cannot be undone.
    </ConfirmButton>
  );
}
