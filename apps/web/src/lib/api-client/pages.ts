import "server-only";
import { z, type ZodType } from "zod";
import { callApi } from "./session-client";

export function pageOf<T>(item: ZodType<T>) {
  return z.object({
    items: z.array(item),
    limit: z.number(),
    offset: z.number(),
    total: z.number(),
  });
}

const MOST_PER_REQUEST = 100;

/** Everything in a list. Only for lists that stay short. */
export async function listAll<T>(
  path: `/${string}`,
  item: ZodType<T>,
  tenantId?: string,
): Promise<T[]> {
  const items: T[] = [];
  for (;;) {
    const query = new URLSearchParams({
      limit: String(MOST_PER_REQUEST),
      offset: String(items.length),
    });
    const page = await callApi({ path: `${path}?${query}`, schema: pageOf(item), tenantId });
    items.push(...page.items);
    if (page.items.length === 0 || items.length >= page.total) return items;
  }
}
