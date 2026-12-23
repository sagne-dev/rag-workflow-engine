import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { connectGitHub, replaceToken } from "@/features/integrations/actions";
import { GitHubForm } from "@/features/integrations/github-form";
import { ReplaceTokenForm } from "@/features/integrations/replace-token-form";

vi.mock("@/features/integrations/actions", () => ({ connectGitHub: vi.fn(), replaceToken: vi.fn() }));

const TOKEN = `github_pat_${"a".repeat(30)}`;

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function fill(label: string, value: string): HTMLInputElement {
  const input = screen.getByLabelText<HTMLInputElement>(label);
  fireEvent.change(input, { target: { value } });
  return input;
}

describe("GitHubForm", () => {
  it("connects a repository and forgets the token", async () => {
    vi.mocked(connectGitHub).mockResolvedValue({ ok: true, value: undefined });
    render(<GitHubForm slug="acme" />);
    fill("Repository", " acme/support ");
    const token = fill("Token", ` ${TOKEN}\n`);
    expect(token.type).toBe("password");
    fireEvent.click(screen.getByRole("button", { name: "Connect" }));
    expect(await screen.findByText("acme/support is connected.")).toBeTruthy();
    expect(connectGitHub).toHaveBeenCalledWith("acme", "acme/support", TOKEN);
    expect(token.value).toBe("");
  });

  it("keeps the input and says why GitHub refused", async () => {
    const error = "This repository is public, so everyone could read the tickets.";
    vi.mocked(connectGitHub).mockResolvedValue({ ok: false, error });
    render(<GitHubForm slug="acme" />);
    const repository = fill("Repository", "acme/open");
    fill("Token", TOKEN);
    fireEvent.click(screen.getByRole("button", { name: "Connect" }));
    expect((await screen.findByRole("alert")).textContent).toContain("is public");
    expect(repository.value).toBe("acme/open");
  });

  it("refuses older kinds of tokens", () => {
    render(<GitHubForm slug="acme" />);
    fill("Repository", "acme/support");
    const token = fill("Token", `ghp_${"a".repeat(36)}`);
    expect(token.checkValidity()).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Connect" }));
    expect(connectGitHub).not.toHaveBeenCalled();
  });
});

describe("ReplaceTokenForm", () => {
  it("replaces the token", async () => {
    vi.mocked(replaceToken).mockResolvedValue({ ok: true, value: undefined });
    render(<ReplaceTokenForm slug="acme" id="1" target="acme/support" />);
    const token = fill("New token", TOKEN);
    fireEvent.click(screen.getByText("Save token"));
    expect(await screen.findByText(/new token works/)).toBeTruthy();
    expect(replaceToken).toHaveBeenCalledWith("acme", "1", TOKEN);
    expect(token.value).toBe("");
  });
});
