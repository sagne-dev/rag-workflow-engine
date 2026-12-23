import { describe, expect, it } from "vitest";
import { suggestSlug } from "@/features/organizations/suggest-slug";

describe("suggestSlug", () => {
  it.each([
    ["Acme", "acme"],
    ["  Müller & Söhne  ", "muller-sohne"],
    ["A--B__C", "a-b-c"],
    ["東京", ""],
    [`${"a".repeat(49)} bc`, "a".repeat(49)],
  ])("turns %j into %j", (name, slug) => {
    expect(suggestSlug(name)).toBe(slug);
  });
});
