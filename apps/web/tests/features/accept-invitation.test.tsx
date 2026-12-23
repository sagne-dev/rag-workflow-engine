import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AcceptInvitation } from "@/features/invitations/accept-invitation";
import { acceptInvitation } from "@/features/invitations/actions";
import { invitationLink } from "@/features/invitations/link";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/features/invitations/actions", () => ({ acceptInvitation: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  window.sessionStorage.clear();
  window.history.replaceState(null, "", "/");
});

function open(token: string) {
  const link = new URL(invitationLink(window.location.origin, token));
  window.history.replaceState(null, "", link.pathname + link.hash);
}

describe("AcceptInvitation", () => {
  it("hides the secret from the address bar and keeps it while signing in", () => {
    open("secret");
    render(<AcceptInvitation />);
    expect(window.location.href).not.toContain("secret");
    expect(screen.getByRole("link", { name: "Sign in to continue" }).outerHTML).not.toContain("secret");
    cleanup();
    render(<AcceptInvitation email="bob@example.test" />);
    expect(screen.getByRole("button", { name: "Accept invitation" })).toBeTruthy();
  });

  it("joins only after a click, then forgets the secret", async () => {
    vi.mocked(acceptInvitation).mockResolvedValue({ ok: true, value: "acme" });
    open("secret");
    render(<AcceptInvitation email="bob@example.test" />);
    expect(acceptInvitation).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/o/acme/chat"));
    expect(acceptInvitation).toHaveBeenCalledWith("secret");
    expect(window.sessionStorage).toHaveLength(0);
  });

  it("explains a refusal", async () => {
    vi.mocked(acceptInvitation).mockResolvedValue({ ok: false, error: "Expired." });
    open("secret");
    render(<AcceptInvitation email="bob@example.test" />);
    fireEvent.click(screen.getByRole("button"));
    expect((await screen.findByRole("alert")).textContent).toBe("Expired.");
  });

  it("explains an incomplete link", () => {
    render(<AcceptInvitation email="bob@example.test" />);
    expect(screen.getByRole("alert").textContent).toContain("incomplete");
  });
});
