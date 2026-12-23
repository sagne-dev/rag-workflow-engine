import type { Metadata } from "next";
import { Chat } from "@/features/chat/chat";
import { ConversationShell } from "@/features/chat/conversation-shell";
import { DeleteConversationButton } from "@/features/chat/delete-conversation-button";
import { getConversation } from "@/features/chat/queries";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { forPage } from "@/lib/api-client/for-page";

export const metadata: Metadata = { title: "Conversation" };

export default async function ConversationPage({
  params,
}: PageProps<"/o/[slug]/chat/[conversation]">) {
  const { slug, conversation: id } = await params;
  const organization = await getOrganizationForPage(slug);
  const conversation = await forPage(getConversation(organization.id, id));
  return (
    <ConversationShell
      organization={organization}
      currentId={conversation.id}
      actions={<DeleteConversationButton slug={organization.slug} id={conversation.id} />}
    >
      <h1 className="sr-only">Conversation: {conversation.title}</h1>
      <Chat
        slug={organization.slug}
        conversationId={conversation.id}
        messages={conversation.messages}
      />
    </ConversationShell>
  );
}
