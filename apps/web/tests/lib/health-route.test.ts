import { expect, test, vi } from "vitest";
import { GET } from "@/app/api/health/route";
import { getSystemStatus } from "@/features/system-status/get-system-status";

vi.mock("@/features/system-status/get-system-status", () => ({ getSystemStatus: vi.fn() }));

test.each([
  [200, { api: "ok", checks: { database: "ok", redis: "ok" } }],
  [503, { api: "ok", checks: { database: "ok", redis: "unavailable" } }],
  [503, { api: "unavailable" }],
] as const)("answers %i for %o", async (expected, status) => {
  vi.mocked(getSystemStatus).mockResolvedValue(status);
  expect((await GET()).status).toBe(expected);
});
