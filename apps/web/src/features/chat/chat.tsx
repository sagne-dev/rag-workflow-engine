"use client";

import { useRouter } from "next/navigation";
import { type ReactNode, useEffect, useRef, useState, useTransition } from "react";
import { Button } from "@/components/ui/button";
import { controlClass } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { ask } from "./ask";
import { Answer, Question } from "./message-view";
import { LATEST, type Message } from "./types";

interface ChatProps {
  slug: string;
  conversationId?: string;
  messages?: Message[];
  /** Shown before the first question. */
  children?: ReactNode;
}

export function Chat({ slug, conversationId, messages = [], children }: ChatProps) {
  const router = useRouter();
  const [text, setText] = useState("");
  const [asked, setAsked] = useState<string>();
  const [error, setError] = useState<string>();
  const [showing, startShowing] = useTransition();
  const [asking, setAsking] = useState(false);
  const open = useRef(false);
  const latest = useRef<HTMLElement>(null);
  const busy = asking || showing;

  useEffect(() => {
    open.current = true;
    return () => {
      open.current = false;
    };
  }, []);

  useEffect(() => {
    latest.current?.scrollIntoView({ block: "start" });
    if (window.location.hash === `#${LATEST}`) latest.current?.focus({ preventScroll: true });
  }, []);

  useEffect(() => {
    if (asked) latest.current?.scrollIntoView({ block: "start" });
  }, [asked]);

  async function send() {
    const question = text.trim();
    if (!question || busy) return;
    setAsking(true);
    setAsked(question);
    setError(undefined);
    setText("");
    try {
      const id = await ask(slug, question, conversationId);
      // The page reads the saved conversation, so what is shown is what was stored.
      startShowing(() => {
        setAsked(undefined);
        if (conversationId || !open.current) router.refresh();
        else router.push(`/o/${slug}/chat/${id}#${LATEST}`);
      });
    } catch (failure) {
      setAsked(undefined);
      setText((current) => current || question);
      setError((failure as Error).message);
      router.refresh(); // The answer may have been saved all the same.
    } finally {
      setAsking(false);
    }
  }

  const turns = toTurns(messages);
  return (
    <>
      <div
        role="log"
        aria-label="Questions and answers"
        aria-busy={busy}
        className="flex flex-1 flex-col gap-12"
      >
        {turns.map(({ question, answer }, index) => (
          <article
            key={question.id}
            ref={index === turns.length - 1 && !asked ? latest : undefined}
            tabIndex={-1}
            className="flex scroll-mt-6 flex-col gap-4 outline-none"
          >
            <Question text={question.parts.map((part) => part.text).join("\n")} />
            {answer && <Answer message={answer} />}
          </article>
        ))}
        {asked && (
          <article ref={latest} className="flex scroll-mt-6 flex-col gap-4">
            <Question text={asked} />
            <p className="text-muted">
              Reading your documents and checking the quotes. This can take a minute.
            </p>
          </article>
        )}
        {turns.length === 0 && !asked && children}
      </div>
      <form
        className="sticky bottom-0 flex flex-col gap-2 bg-background pt-2 pb-4"
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex items-end gap-2">
          <textarea
            aria-label="Your question"
            placeholder={turns.length ? "Ask a follow-up question" : "Ask about your documents"}
            className={`${controlClass} field-sizing-content max-h-48 resize-none`}
            rows={1}
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
              const isEnter = event.key === "Enter" && !event.shiftKey;
              // Input methods, for example for Japanese, use Enter to accept a word.
              if (!isEnter || event.nativeEvent.isComposing) return;
              event.preventDefault();
              void send();
            }}
          />
          <Button type="submit" disabled={busy || !text.trim()}>
            {busy ? "Asking…" : "Ask"}
          </Button>
        </div>
      </form>
    </>
  );
}

/** Each question with its answer. The API stores them in turn. */
function toTurns(messages: Message[]): { question: Message; answer?: Message }[] {
  return messages.flatMap((message, index) => {
    if (message.role !== "user") return [];
    const next = messages[index + 1];
    return [{ question: message, answer: next?.role === "assistant" ? next : undefined }];
  });
}
