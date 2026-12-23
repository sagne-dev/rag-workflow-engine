import "server-only";
import { revalidatePath } from "next/cache";
import { ApiError, ApiUnavailableError } from "./client";
import { SignedOutError } from "./session-client";

export type ActionResult<T = undefined> = { ok: true; value: T } | { ok: false; error: string };

const UNAVAILABLE = "The service is not available right now. Try again in a moment.";
const SIGNED_OUT = "Your session has ended. Reload the page to sign in again.";

/** The message to show for a failed API call. Anything unexpected is thrown again. */
export function describeFailure(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof ApiUnavailableError) return UNAVAILABLE;
  if (error instanceof SignedOutError) return SIGNED_OUT;
  throw error;
}

/** Runs a change and turns refusals into a message. Pages then show current data. */
export async function forAction<T>(change: () => Promise<T>): Promise<ActionResult<T>> {
  try {
    return { ok: true, value: await change() };
  } catch (error) {
    return { ok: false, error: describeFailure(error) };
  } finally {
    revalidatePath("/", "layout"); // Even a refusal can mean that the page was outdated.
  }
}
