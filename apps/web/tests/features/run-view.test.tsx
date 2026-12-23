import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { RunView } from "@/features/workflows/run-view";
import { type Run, runSchema } from "@/features/workflows/types";

afterEach(cleanup);

const ME = crypto.randomUUID();
const OTHER = { id: crypto.randomUUID(), name: "Bob" };

function request(change: Partial<Run> = {}): Run {
  return {
    id: crypto.randomUUID(),
    action: "report_problem",
    title: "The door is stuck",
    status: "waiting",
    requested_by: { id: ME, name: "Alice" },
    created_at: "2026-01-02T03:04:05Z",
    ticket: { title: "The door is stuck", body: "It does not open.", labels: ["priority: high"] },
    destination: { provider: "github", target: "acme/tickets" },
    approval_required: true,
    error_code: null,
    decided_by: null,
    decided_at: null,
    finished_at: null,
    expires_at: "2026-01-09T03:04:05Z",
    external_id: null,
    external_url: null,
    allowed: [],
    ...change,
  };
}

describe("RunView", () => {
  it("shows exactly what is sent and where", () => {
    render(<RunView run={request()} userId={ME} />);
    expect(screen.getByText("It does not open.")).toBeTruthy();
    expect(screen.getByText("Labels: priority: high")).toBeTruthy();
    expect(screen.getByText("GitHub Issues in acme/tickets")).toBeTruthy();
    expect(screen.getByText(/Someone else has to approve it/)).toBeTruthy();
  });

  it("shows hostile text as text", () => {
    const body = '<img src=x onerror="alert(1)"> [link](javascript:alert(1))';
    const { container } = render(
      <RunView run={request({ ticket: { title: "x", body, labels: [] } })} userId={ME} />,
    );
    expect(screen.getByText(body)).toBeTruthy();
    expect(container.querySelector("img, a")).toBeNull();
  });

  it("links to the ticket and names who approved it", () => {
    const run = request({
      status: "succeeded",
      decided_by: OTHER,
      decided_at: "2026-01-02T04:00:00Z",
      external_id: "#7",
      external_url: "https://github.com/acme/tickets/issues/7",
    });
    render(<RunView run={run} userId={ME} />);
    expect(screen.getByRole("link").getAttribute("href")).toBe(run.external_url);
    expect(screen.getByText(/by Bob/)).toBeTruthy();
  });

  it("says when it is not known whether a ticket exists", () => {
    render(<RunView run={request({ status: "unclear", error_code: "NO_ANSWER" })} userId={ME} />);
    expect(screen.getByText(/may or may not exist/)).toBeTruthy();
    expect(screen.queryByText(/No ticket was created/)).toBeNull();
  });
});

describe("runSchema", () => {
  it.each(["javascript:alert(1)", "http://github.com/x", "data:text/html,x"])(
    "refuses %s as the address of a ticket",
    (external_url) => expect(runSchema.safeParse(request({ external_url })).success).toBe(false),
  );
});
