import type { ZodType } from "zod";

/** The API could not be reached, or replied with something unexpected. */
export class ApiUnavailableError extends Error {
  override name = "ApiUnavailableError";
}

interface ApiRequest<T> {
  path: `/${string}`;
  schema: ZodType<T>;
  /** Non-2xx statuses whose body also matches `schema`. */
  acceptStatuses?: readonly number[];
}

/** Server-side API call. Responses are validated, not merely cast to a type. */
export async function apiGet<T>({
  path,
  schema,
  acceptStatuses = [],
}: ApiRequest<T>): Promise<T> {
  const baseUrl = process.env.API_BASE_URL ?? "http://127.0.0.1:8000";
  try {
    const response = await fetch(`${baseUrl}/api/v1${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    if (!response.ok && !acceptStatuses.includes(response.status)) {
      throw new Error(`Unexpected status ${response.status}`);
    }
    return schema.parse(await response.json());
  } catch (cause) {
    throw new ApiUnavailableError(`GET ${path} failed`, { cause });
  }
}
