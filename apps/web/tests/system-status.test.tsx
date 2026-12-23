import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getSystemStatus } from "@/features/system-status/get-system-status";
import { SystemStatusView } from "@/features/system-status/system-status-view";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function stubResponse(body: unknown, status = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(body, { status })),
  );
}

describe("getSystemStatus", () => {
  it("returns the checks when the API is ready", async () => {
    stubResponse({ status: "ready", checks: { database: "ok", redis: "ok" } });
    expect(await getSystemStatus()).toEqual({
      api: "ok",
      checks: { database: "ok", redis: "ok" },
    });
  });

  it("keeps the checks from a 503 readiness response", async () => {
    stubResponse({ status: "not_ready", checks: { database: "unavailable" } }, 503);
    expect(await getSystemStatus()).toEqual({
      api: "ok",
      checks: { database: "unavailable" },
    });
  });

  it.each([
    ["an unexpected body", { hello: "world" }, 200],
    ["a server error", { error: { code: "INTERNAL_ERROR" } }, 500],
  ])("treats %s as unavailable", async (_name, body, status) => {
    stubResponse(body, status);
    expect(await getSystemStatus()).toEqual({ api: "unavailable" });
  });

  it("treats a network failure as unavailable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    expect(await getSystemStatus()).toEqual({ api: "unavailable" });
  });
});

describe("SystemStatusView", () => {
  it("shows each service", () => {
    render(
      <SystemStatusView
        status={{ api: "ok", checks: { database: "ok", redis: "unavailable" } }}
      />,
    );
    expect(screen.getByText("Database")).toBeTruthy();
    expect(screen.getAllByText("Running")).toHaveLength(2);
    expect(screen.getAllByText("Unavailable")).toHaveLength(1);
  });

  it("explains how to start the backend when the API is down", () => {
    render(<SystemStatusView status={{ api: "unavailable" }} />);
    expect(screen.getByText("docker compose up")).toBeTruthy();
  });
});
