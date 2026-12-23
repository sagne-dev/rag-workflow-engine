import { documentSchema } from "@/features/documents/types";
import { getOrganization } from "@/features/organizations/queries";
import { ApiError } from "@/lib/api-client/client";
import { forRoute } from "@/lib/api-client/for-route";
import { callApi } from "@/lib/api-client/session-client";

const UPLOAD_LIMIT_MS = 5 * 60_000;

/** Passes an upload on to the API as it arrives. The API checks its type and size. */
export async function POST(request: Request, { params }: RouteContext<"/api/o/[slug]/documents">) {
  return forRoute(request, async () => {
    const { id: tenantId } = await getOrganization((await params).slug);
    const type = request.headers.get("content-type");
    if (!request.body || !type) throw new ApiError(422, "FILE_MISSING", "Choose a file.");
    const { id } = await callApi({
      method: "POST",
      path: "/documents",
      tenantId,
      stream: { body: request.body, headers: { "Content-Type": type } },
      timeout: UPLOAD_LIMIT_MS,
      schema: documentSchema,
    });
    return { id };
  });
}
