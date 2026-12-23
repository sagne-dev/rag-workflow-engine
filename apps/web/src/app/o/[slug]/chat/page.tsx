import type { Metadata } from "next";
import Link from "next/link";
import { Chat } from "@/features/chat/chat";
import { ConversationShell } from "@/features/chat/conversation-shell";
import { listDocuments } from "@/features/documents/queries";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { may } from "@/features/organizations/types";
import { forPage } from "@/lib/api-client/for-page";

export const metadata: Metadata = { title: "Chat" };

export default async function ChatPage({ params }: PageProps<"/o/[slug]/chat">) {
  const organization = await getOrganizationForPage((await params).slug);
  const ready = await forPage(listDocuments(organization.id, 1, "indexed"));
  return (
    <ConversationShell organization={organization}>
      <h1 className="text-2xl font-semibold">Ask your documents</h1>
      <Chat slug={organization.slug}>
        {ready.total > 0 ? (
          <p className="text-muted">
            Every statement in an answer comes with the exact words it is based on, so you can check
            it. {ready.total === 1 ? "One document is" : `${ready.total} documents are`} ready.
          </p>
        ) : (
          <p className="text-muted">
            No document is ready yet, so questions cannot be answered.{" "}
            <Link
              href={`/o/${organization.slug}/documents`}
              className="text-accent underline underline-offset-4"
            >
              {may(organization, "documents:upload") ? "Upload a document" : "See the documents"}
            </Link>
          </p>
        )}
      </Chat>
    </ConversationShell>
  );
}
