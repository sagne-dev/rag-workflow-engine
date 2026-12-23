import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { draftProblem, submitRequest } from "@/features/workflows/actions";
import { ReportProblemForm } from "@/features/workflows/report-problem-form";

vi.mock("@/features/workflows/actions", () => ({ draftProblem: vi.fn(), submitRequest: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("ReportProblemForm", () => {
  it("uses the same key when it is sent again after a lost connection", async () => {
    vi.mocked(submitRequest).mockRejectedValue(new TypeError("Failed to fetch"));
    render(<ReportProblemForm slug="acme" approvalRequired />);
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Stuck door" } });
    fireEvent.change(screen.getByLabelText("Description"), { target: { value: "It is stuck." } });
    const send = () => fireEvent.click(screen.getByRole("button", { name: "Ask for approval" }));
    send();
    expect((await screen.findByRole("alert")).textContent).toContain("connection was lost");
    expect(screen.getByLabelText("Title")).toHaveProperty("value", "Stuck door");
    send();
    await vi.waitFor(() => expect(submitRequest).toHaveBeenCalledTimes(2));
    const [first, second] = vi.mocked(submitRequest).mock.calls;
    expect(first).toEqual(second);
    expect(first![2]).toEqual({
      title: "Stuck door",
      description: "It is stuck.",
      priority: "normal",
    });
  });

  it("says when nobody has to approve", () => {
    render(<ReportProblemForm slug="acme" approvalRequired={false} />);
    expect(screen.getByRole("button", { name: "Send" })).toBeTruthy();
    expect(screen.getByText(/without approval/)).toBeTruthy();
  });

  it("lets AI fill in the form without sending it", async () => {
    const value = { title: "Stuck door", description: "Since Monday.", priority: "high" } as const;
    vi.mocked(draftProblem).mockResolvedValue({ ok: true, value });
    render(<ReportProblemForm slug="acme" approvalRequired />);
    expect(screen.queryByText(/replaces what is in the form/)).toBeNull();
    fireEvent.change(screen.getByLabelText(/own words/), { target: { value: "The door!" } });
    fireEvent.click(screen.getByRole("button", { name: "Fill in the form" }));
    expect(await screen.findByText(/Check every field/)).toBeTruthy();
    expect(draftProblem).toHaveBeenCalledWith("acme", "The door!");
    expect(screen.getByLabelText("Title")).toHaveProperty("value", "Stuck door");
    expect(screen.getByLabelText("Priority")).toHaveProperty("value", "high");
    expect(screen.getByText(/replaces what is in the form/)).toBeTruthy();
    expect(submitRequest).not.toHaveBeenCalled();
  });

  it("keeps what was typed when AI fails", async () => {
    vi.mocked(draftProblem).mockResolvedValue({ ok: false, error: "Not possible." });
    render(<ReportProblemForm slug="acme" approvalRequired />);
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Stuck door" } });
    fireEvent.change(screen.getByLabelText(/own words/), { target: { value: "The door!" } });
    fireEvent.click(screen.getByRole("button", { name: "Fill in the form" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Not possible.");
    expect(screen.getByLabelText("Title")).toHaveProperty("value", "Stuck door");
  });
});
