import { answerSchema } from "./types";

const LOST =
  "The connection was lost. Your answer may still arrive: reload the page in a moment before asking again.";

/** Asks a question and returns the conversation's ID. Rejects with a message for the user. */
export async function ask(
  slug: string,
  question: string,
  conversationId?: string,
): Promise<string> {
  let ok: boolean;
  let reply: unknown;
  try {
    const response = await fetch(`/api/o/${encodeURIComponent(slug)}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, conversation_id: conversationId }),
    });
    ok = response.ok;
    reply = await response.json();
  } catch {
    throw new Error(LOST);
  }
  const answer = answerSchema.safeParse(reply);
  if (ok && answer.success) return answer.data.conversation_id;
  const { error } = (reply ?? {}) as { error?: unknown };
  throw new Error(typeof error === "string" ? error : LOST);
}
