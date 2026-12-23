import { z } from "zod";

const citationSchema = z.object({
  document_id: z.uuid(),
  filename: z.string(),
  page_number: z.number().nullable(),
  quote: z.string(),
});
export type Citation = z.infer<typeof citationSchema>;

const partSchema = z.object({
  text: z.string(),
  citations: z.array(citationSchema),
  source_deleted: z.boolean(),
});

const messageSchema = z.object({
  id: z.uuid(),
  role: z.enum(["user", "assistant"]),
  outcome: z.enum(["answered", "not_found", "unverified"]).nullable(),
  parts: z.array(partSchema),
});
export type Message = z.infer<typeof messageSchema>;

export const conversationSchema = z.object({
  id: z.uuid(),
  title: z.string(),
  updated_at: z.string(),
});
export type Conversation = z.infer<typeof conversationSchema>;

export const conversationDetailSchema = conversationSchema.extend({
  messages: z.array(messageSchema),
});

export const answerSchema = z.object({ conversation_id: z.uuid(), answer: messageSchema });

export const questionSchema = z.object({
  question: z.string(),
  conversation_id: z.uuid().optional(),
});

/** Added to the address after the first answer, to move the reader to it. */
export const LATEST = "latest";
