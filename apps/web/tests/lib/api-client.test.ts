// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { ApiError, ApiUnavailableError, noContent, sendToApi } from "@/lib/api-client/client";

afterEach(() => vi.unstubAllGlobals());

function reply(response: Response) {
  const fetch = vi.fn(async () => response);
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

describe("sendToApi", () => {
  it("sends the token and the organization only when given", async () => {
    const fetch = reply(Response.json({ ok: true }));
    const request = { path: "/x", schema: z.object({ ok: z.boolean() }) } as const;
    await sendToApi({ ...request, tenantId: "t1" }, "secret");
    expect(fetch).toHaveBeenCalledWith(
      "http://api.test/api/v1/x",
      expect.objectContaining({
        headers: { Authorization: "Bearer secret", "X-Tenant-ID": "t1" },
        redirect: "error",
      }),
    );
    reply(Response.json({ ok: true }));
    await sendToApi(request);
  });

  it("passes on the API's own refusals", async () => {
    reply(Response.json({ error: { code: "SLUG_TAKEN", message: "Taken." } }, { status: 409 }));
    const error = await sendToApi({ path: "/x", schema: z.unknown() }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, code: "SLUG_TAKEN", message: "Taken." });
  });

  it.each([
    ["a crash", Response.json({ error: { code: "X", message: "Details" } }, { status: 500 })],
    ["another server's error page", new Response("<html>", { status: 502 })],
    ["an unexpected body", Response.json({ surprise: 1 })],
  ])("hides %s", async (_name, response) => {
    reply(response);
    const request = sendToApi({ path: "/x", schema: z.object({ ok: z.boolean() }) });
    await expect(request).rejects.toBeInstanceOf(ApiUnavailableError);
  });

  it("accepts replies without a body", async () => {
    reply(new Response(null, { status: 204 }));
    await expect(sendToApi({ path: "/x", schema: noContent })).resolves.toBeUndefined();
  });
});
