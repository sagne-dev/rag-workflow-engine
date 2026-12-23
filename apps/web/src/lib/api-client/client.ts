import "server-only";
import { z, type ZodType } from "zod";
import { getConfig } from "@/lib/config";

/** The API could not be reached, or replied with something unexpected. */
export class ApiUnavailableError extends Error {
  override name = "ApiUnavailableError";
}

/** The API refused the request. `message` is written for users. */
export class ApiError extends Error {
  override name = "ApiError";

  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

const errorSchema = z.object({ error: z.object({ code: z.string(), message: z.string() }) });

/** For replies without a body. */
export const noContent = z.undefined();

export interface ApiRequest<T> {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  path: `/${string}`;
  schema: ZodType<T>;
  tenantId?: string;
  json?: unknown;
  /** A body to pass on as it arrives, with its content type. */
  stream?: { body: ReadableStream<Uint8Array>; headers: Record<string, string> };
  /** Non-2xx statuses whose body also matches `schema`. */
  acceptStatuses?: readonly number[];
  timeout?: number;
}

/** Server-side API call. Responses are validated, not merely cast to a type. */
export async function sendToApi<T>(request: ApiRequest<T>, accessToken?: string): Promise<T> {
  const { method = "GET", path, schema, tenantId, json, stream, timeout = 10_000 } = request;
  let status: number;
  let body: unknown;
  try {
    const response = await fetch(`${getConfig().API_BASE_URL}/api/v1${path}`, {
      method,
      headers: {
        ...(accessToken && { Authorization: `Bearer ${accessToken}` }),
        ...(tenantId && { "X-Tenant-ID": tenantId }),
        ...(json !== undefined && { "Content-Type": "application/json" }),
        ...stream?.headers,
      },
      body: stream ? stream.body : json === undefined ? undefined : JSON.stringify(json),
      ...(stream && { duplex: "half" }), // Required by fetch for streams.
      redirect: "error",
      cache: "no-store",
      signal: AbortSignal.timeout(timeout),
    });
    status = response.status;
    const text = await response.text();
    body = text ? JSON.parse(text) : undefined;
  } catch (cause) {
    throw new ApiUnavailableError(`${method} ${path} failed`, { cause });
  }
  if ((status < 200 || status > 299) && !request.acceptStatuses?.includes(status)) {
    const refusal = errorSchema.safeParse(body);
    if (refusal.success && status !== 500) {
      throw new ApiError(status, refusal.data.error.code, refusal.data.error.message);
    }
    throw new ApiUnavailableError(`${method} ${path} replied with status ${status}`);
  }
  const reply = schema.safeParse(body);
  if (!reply.success) {
    throw new ApiUnavailableError(`${method} ${path} replied with an unexpected body`);
  }
  return reply.data;
}
