import { z } from "zod";
import { ApiError } from "./client";

/**
 * An ID for use in an API path. Anything else, such as "..", could turn the request into
 * a different one, and no such thing exists anyway.
 */
export function idSegment(id: unknown): string {
  const uuid = z.uuid().safeParse(id);
  if (!uuid.success) throw new ApiError(404, "NOT_FOUND", "This no longer exists.");
  return uuid.data;
}
