"use client";

import { ConfirmButton } from "@/components/ui/confirm-button";
import { deleteDocument } from "./actions";

export function DeleteDocumentButton({ slug, id, name }: { slug: string; id: string; name: string }) {
  return (
    <ConfirmButton
      label="Delete"
      describedAs={`Delete ${name}`}
      question={`Delete “${name}”?`}
      onConfirm={() => deleteDocument(slug, id)}
    >
      The file and everything quoted from it are erased for everyone in the organization. This
      cannot be undone.
    </ConfirmButton>
  );
}
