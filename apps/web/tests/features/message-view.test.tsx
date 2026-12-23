import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Answer, Question } from "@/features/chat/message-view";
import type { Message } from "@/features/chat/types";

afterEach(cleanup);

const HOSTILE = '<img src=x onerror="alert(1)">[link](javascript:alert(1))';

function answer(change: Partial<Message>): Message {
  return { id: crypto.randomUUID(), role: "assistant", outcome: "answered", parts: [], ...change };
}

const citation = {
  document_id: crypto.randomUUID(),
  filename: "handbook.pdf",
  page_number: 7,
  quote: "The office opens at nine.",
};

describe("Answer", () => {
  it("shows the quote, file and page under each statement", () => {
    const parts = [{ text: "It opens at 9.", citations: [citation], source_deleted: false }];
    render(<Answer message={answer({ parts })} />);
    expect(screen.getByRole("blockquote").textContent).toBe(citation.quote);
    expect(screen.getByText("handbook.pdf, page 7")).toBeTruthy();
    expect(screen.queryByText("Source deleted.")).toBeNull();
  });

  it("leaves out the page for text files", () => {
    const citations = [{ ...citation, filename: "a.txt", page_number: null }];
    render(<Answer message={answer({ parts: [{ text: "x", citations, source_deleted: false }] })} />);
    expect(screen.getByText("a.txt")).toBeTruthy();
  });

  it("says when a source was deleted", () => {
    const parts = [{ text: "It opens at 9.", citations: [], source_deleted: true }];
    render(<Answer message={answer({ parts })} />);
    expect(screen.getByText("Source deleted.")).toBeTruthy();
  });

  it.each([
    ["not_found", "Not in your documents"],
    ["unverified", "Could not be verified"],
  ] as const)("explains the outcome %s", (outcome, title) => {
    render(<Answer message={answer({ outcome })} />);
    expect(screen.getByText(title)).toBeTruthy();
  });

  it("never turns text into markup", () => {
    const citations = [{ ...citation, filename: HOSTILE, quote: HOSTILE }];
    const { container } = render(
      <>
        <Question text={HOSTILE} />
        <Answer message={answer({ parts: [{ text: HOSTILE, citations, source_deleted: false }] })} />
      </>,
    );
    expect(container.querySelector("img, a")).toBeNull();
    expect(container.textContent.split(HOSTILE)).toHaveLength(5);
  });
});
