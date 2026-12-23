import Link from "next/link";
import type { ReactNode } from "react";
import type { Organization } from "@/features/organizations/types";
import { forPage } from "@/lib/api-client/for-page";
import { listConversations } from "./queries";

const RECENT = 15;

interface ConversationShellProps {
  organization: Organization;
  currentId?: string;
  /** Next to the links above the conversation. */
  actions?: ReactNode;
  children: ReactNode;
}

/** The chat with recent conversations beside it, or behind a link on small screens. */
export async function ConversationShell({
  organization,
  currentId,
  actions,
  children,
}: ConversationShellProps) {
  const recent = await forPage(listConversations(organization.id, RECENT));
  const base = `/o/${organization.slug}/chat`;
  const link = "text-accent underline underline-offset-4";
  return (
    <div className="flex flex-1">
      <aside
        aria-label="Recent conversations"
        className="hidden w-64 shrink-0 border-r border-border p-4 lg:block"
      >
        <div className="sticky top-4 flex max-h-[calc(100dvh-2rem)] flex-col gap-3 overflow-y-auto p-1 text-sm">
          <p className="font-medium">Your conversations</p>
          {recent.items.length === 0 && (
            <p className="text-muted">Only you can see the questions you ask.</p>
          )}
          <ul className="flex flex-col gap-1">
            {recent.items.map(({ id, title }) => (
              <li key={id}>
                <Link
                  href={`${base}/${id}`}
                  aria-current={id === currentId ? "page" : undefined}
                  className={`block truncate rounded-md px-2 py-2 hover:bg-panel ${
                    id === currentId ? "bg-panel font-medium" : "text-muted"
                  }`}
                >
                  {title}
                </Link>
              </li>
            ))}
          </ul>
          {recent.total > RECENT && (
            <Link href={`${base}/history`} className={link}>
              All conversations
            </Link>
          )}
        </div>
      </aside>
      <div className="mx-auto flex w-full max-w-3xl min-w-0 flex-col gap-6 px-4 pt-4 sm:px-6">
        <div className="flex min-h-10 flex-wrap items-center gap-x-4 gap-y-1 text-sm">
          {currentId && (
            <Link href={base} className={link}>
              New conversation
            </Link>
          )}
          {recent.total > 0 && (
            <Link href={`${base}/history`} className={`${link} lg:hidden`}>
              Your conversations
            </Link>
          )}
          {actions && <div className="ml-auto">{actions}</div>}
        </div>
        {children}
      </div>
    </div>
  );
}
