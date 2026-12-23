import type { Metadata } from "next";
import Link from "next/link";
import { LocalTime } from "@/components/ui/local-time";
import { Pagination } from "@/components/ui/pagination";
import { listConversations } from "@/features/chat/queries";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { forPage } from "@/lib/api-client/for-page";
import { pageNumber } from "@/lib/search-params";

export const metadata: Metadata = { title: "Your conversations" };

const PER_PAGE = 25;

export default async function HistoryPage({
  params,
  searchParams,
}: PageProps<"/o/[slug]/chat/history">) {
  const organization = await getOrganizationForPage((await params).slug);
  const page = pageNumber((await searchParams).page);
  const conversations = await forPage(listConversations(organization.id, PER_PAGE, page));
  const base = `/o/${organization.slug}/chat`;
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h1 className="text-2xl font-semibold">Your conversations</h1>
        <Link href={base} className="text-sm text-accent underline underline-offset-4">
          New conversation
        </Link>
      </div>
      <p className="text-sm text-muted">Only you can see them.</p>
      {conversations.items.length > 0 ? (
        <ul className="divide-y divide-border border-y border-border">
          {conversations.items.map(({ id, title, updated_at }) => (
            <li key={id}>
              <Link href={`${base}/${id}`} className="flex flex-col gap-1 px-1 py-3 hover:bg-panel">
                <span className="truncate font-medium">{title}</span>
                <span className="text-sm text-muted">
                  <LocalTime value={updated_at} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted">No conversations here.</p>
      )}
      <Pagination
        page={page}
        perPage={PER_PAGE}
        total={conversations.total}
        href={(toPage) => `${base}/history?page=${toPage}`}
      />
    </div>
  );
}
