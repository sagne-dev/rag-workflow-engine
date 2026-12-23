import { describe, expect, it } from "vitest";
import { idSegment } from "@/lib/api-client/id-segment";

describe("idSegment", () => {
  it("keeps IDs", () => {
    const id = crypto.randomUUID();
    expect(idSegment(id)).toBe(id);
  });

  it.each(["..", ".", "", "a/b", "1?x=1", undefined, { id: 1 }])("refuses %j", (id) => {
    expect(() => idSegment(id)).toThrow("This no longer exists.");
  });
});
