import "server-only";
import { isFromOurPages } from "@/lib/auth/same-origin";
import { ApiError } from "./client";
import { describeFailure } from "./for-action";
import { SignedOutError } from "./session-client";

/**
 * Answers a request that one of our own pages sent with fetch or XMLHttpRequest: the
 * result as JSON, or `{ error }` with a message for the user.
 */
export async function forRoute(request: Request, handle: () => Promise<unknown>): Promise<Response> {
  if (!isFromOurPages(request)) return failure("This request came from another website.", 403);
  try {
    return Response.json(await handle());
  } catch (error) {
    return failure(describeFailure(error), statusOf(error));
  }
}

function statusOf(error: unknown): number {
  if (error instanceof ApiError) return error.status;
  return error instanceof SignedOutError ? 401 : 503;
}

function failure(message: string, status: number): Response {
  return Response.json({ error: message }, { status });
}
