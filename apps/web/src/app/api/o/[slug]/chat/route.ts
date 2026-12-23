import { answerSchema, questionSchema } from "@/features/chat/types";
import { getOrganization } from "@/features/organizations/queries";
import { ApiError } from "@/lib/api-client/client";
import { forRoute } from "@/lib/api-client/for-route";
import { callApi } from "@/lib/api-client/session-client";

const ANSWER_LIMIT_MS = 3 * 60_000;

/**
 * Asks a question. Not a server action: a browser runs those one at a time, so nothing
 * else could be changed while waiting for an answer.
 */
export async function POST(request: Request, { params }: RouteContext<"/api/o/[slug]/chat">) {
  return forRoute(request, async () => {
    const question = questionSchema.safeParse(await request.json().catch(() => null));
    if (!question.success) throw new ApiError(422, "INVALID_QUESTION", "Enter a question.");
    const { id: tenantId } = await getOrganization((await params).slug);
    return callApi({
      method: "POST",
      path: "/chat/query",
      tenantId,
      json: question.data,
      timeout: ANSWER_LIMIT_MS,
      schema: answerSchema,
    });
  });
}
