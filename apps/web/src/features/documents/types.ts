import { z } from "zod";

export const STATUSES = ["queued", "processing", "indexed", "failed"] as const;
export const statusSchema = z.enum(STATUSES);
export type DocumentStatus = z.infer<typeof statusSchema>;

export const documentSchema = z.object({
  id: z.uuid(),
  filename: z.string(),
  size_bytes: z.number(),
  status: statusSchema,
  error_code: z.string().nullable(),
  page_count: z.number().nullable(),
  uploaded_by: z.uuid(),
  created_at: z.string(),
});
export type Document = z.infer<typeof documentSchema>;

export const STATUS_LABELS: Record<DocumentStatus, string> = {
  queued: "Waiting",
  processing: "Processing",
  indexed: "Ready",
  failed: "Failed",
};

const FAILURES: Record<string, string> = {
  NO_TEXT_FOUND: "No text was found. Scanned pages cannot be read.",
  PDF_ENCRYPTED: "This PDF needs a password. Upload a version without one.",
  PDF_DAMAGED: "This PDF is damaged and cannot be read.",
  PDF_TOO_COMPLEX: "Reading this PDF took too long. Try splitting it into smaller files.",
  TOO_MANY_PAGES: "This document has too many pages. Split it into smaller files.",
  TEXT_TOO_LONG: "This document contains too much text. Split it into smaller files.",
  EMBEDDING_REJECTED: "The AI provider did not accept this text.",
  BUDGET_REACHED:
    "The AI budget of this organization was used up. Process it again when there is budget.",
  SERVICE_BUDGET_REACHED: "This service has used up its AI budget. Process it again later.",
};

export function describeDocumentFailure(code: string | null): string {
  return (code && FAILURES[code]) || "Processing did not work. Processing it again may help.";
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${Math.round(bytes / 1024)} KB`;
  const megabytes = bytes / 1024 ** 2;
  return `${megabytes.toLocaleString("en-US", { maximumFractionDigits: 1 })} MB`;
}
