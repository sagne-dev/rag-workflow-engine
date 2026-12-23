import "server-only";
import { getAccessToken } from "@/lib/auth/session";
import { ApiError, type ApiRequest, sendToApi } from "./client";

/** Nobody is signed in, or the session has ended. */
export class SignedOutError extends Error {
  override name = "SignedOutError";
}

/** Calls the API as the signed-in user. */
export async function callApi<T>(request: ApiRequest<T>): Promise<T> {
  const accessToken = await getAccessToken();
  if (!accessToken) throw new SignedOutError();
  try {
    return await sendToApi(request, accessToken);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) throw new SignedOutError();
    throw error;
  }
}
