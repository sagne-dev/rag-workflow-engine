import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { KeepCurrent } from "@/components/keep-current";
import { Pagination } from "@/components/ui/pagination";
import { getCurrentUser } from "@/features/auth/current-user";
import { DocumentList } from "@/features/documents/document-list";
import { DOCUMENTS_PER_PAGE, listDocuments } from "@/features/documents/queries";
import { type DocumentStatus, STATUS_LABELS, STATUSES, statusSchema } from "@/features/documents/types";
import { UploadPanel } from "@/features/documents/upload-panel";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { may } from "@/features/organizations/types";
import { forPage, signInPath } from "@/lib/api-client/for-page";
import { getConfig } from "@/lib/config";
import { pageNumber, single } from "@/lib/search-params";

export const metadata: Metadata = { title: "Documents" };

export default async function DocumentsPage({
  params,
  searchParams,
}: PageProps<"/o/[slug]/documents">) {
  const organization = await getOrganizationForPage((await params).slug);
  const user = (await getCurrentUser()) ?? redirect(await signInPath());
  const query = await searchParams;
  const status = statusSchema.safeParse(single(query.status)).data;
  const page = pageNumber(query.page);
  const documents = await forPage(listDocuments(organization.id, page, status));

  const href = (toStatus?: DocumentStatus, toPage = 1) => {
    const next = new URLSearchParams({
      ...(toStatus && { status: toStatus }),
      ...(toPage > 1 && { page: String(toPage) }),
    });
    return `/o/${organization.slug}/documents${next.size ? `?${next}` : ""}`;
  };
  const mayUpload = may(organization, "documents:upload");

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-semibold">Documents</h1>
      {mayUpload && (
        <UploadPanel slug={organization.slug} maxMegabytes={getConfig().MAX_UPLOAD_SIZE_MB} />
      )}
      <nav aria-label="Filter by status" className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
        {[undefined, ...STATUSES].map((option) => (
          <Link
            key={option ?? "all"}
            href={href(option)}
            aria-current={option === status ? "true" : undefined}
            className={
              option === status
                ? "font-medium underline underline-offset-8"
                : "text-muted hover:text-foreground"
            }
          >
            {option ? STATUS_LABELS[option] : "All"}
          </Link>
        ))}
      </nav>
      {documents.items.length > 0 ? (
        <DocumentList
          documents={documents.items}
          slug={organization.slug}
          userId={user.id}
          mayUpload={mayUpload}
          mayManage={may(organization, "documents:manage")}
        />
      ) : (
        <p className="py-6 text-muted">
          {status || page > 1
            ? "No documents match."
            : mayUpload
              ? "No documents yet. Upload the first one, then ask questions about it."
              : "No documents yet. An owner, admin or member can upload some."}
        </p>
      )}
      <Pagination
        page={page}
        perPage={DOCUMENTS_PER_PAGE}
        total={documents.total}
        href={(toPage) => href(status, toPage)}
      />
      {documents.items.some((item) => item.status === "queued" || item.status === "processing") && (
        <KeepCurrent />
      )}
    </div>
  );
}
