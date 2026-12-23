import "server-only";
import { getConfig } from "@/lib/config";

/**
 * Whether one of our own pages sent this request. Every route handler that changes
 * something must check it; Next.js itself does so for server actions only.
 */
export function isFromOurPages(request: Request): boolean {
  return request.headers.get("origin") === getConfig().WEB_ORIGIN;
}
