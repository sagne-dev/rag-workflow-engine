import { LocalTime } from "@/components/ui/local-time";
import { DeleteDocumentButton } from "./delete-document-button";
import { ReprocessButton } from "./reprocess-button";
import { describeDocumentFailure, type Document, formatSize, STATUS_LABELS } from "./types";

interface DocumentListProps {
  documents: Document[];
  slug: string;
  userId: string;
  mayUpload: boolean;
  mayManage: boolean;
}

export function DocumentList({ documents, slug, userId, mayUpload, mayManage }: DocumentListProps) {
  return (
    <ul className="divide-y divide-border border-y border-border">
      {documents.map(({ id, filename, status, error_code, ...document }) => {
        const isOwn = document.uploaded_by === userId;
        const finished = status === "indexed" || status === "failed";
        return (
          <li key={id} className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2 py-4">
            <div className="flex min-w-0 flex-1 basis-64 flex-col gap-1">
              <p className="font-medium wrap-anywhere">{filename}</p>
              <p className="text-sm text-muted">
                <span className={status === "failed" ? "text-danger" : "text-foreground"}>
                  {STATUS_LABELS[status]}
                </span>
                {" · "}
                {formatSize(document.size_bytes)}
                {document.page_count !== null &&
                  ` · ${document.page_count} ${document.page_count === 1 ? "page" : "pages"}`}
                {" · "}
                <LocalTime value={document.created_at} />
                {isOwn && " · Uploaded by you"}
              </p>
              {status === "failed" && (
                <p className="text-sm">{describeDocumentFailure(error_code)}</p>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              {mayManage && finished && <ReprocessButton slug={slug} id={id} name={filename} />}
              {(mayManage || (mayUpload && isOwn)) && (
                <DeleteDocumentButton slug={slug} id={id} name={filename} />
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
