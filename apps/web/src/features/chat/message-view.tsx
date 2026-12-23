import type { Citation, Message } from "./types";

/** Everything here is plain text: neither answers nor file names may become markup. */
export function Question({ text }: { text: string }) {
  return (
    <h2 className="text-lg font-semibold whitespace-pre-wrap wrap-anywhere">
      <span className="sr-only">Question: </span>
      {text}
    </h2>
  );
}

export function Answer({ message }: { message: Message }) {
  if (message.outcome === "not_found") {
    return (
      <Outcome title="Not in your documents">
        The documents do not contain an answer to this question. Try other words, or check that the
        right document has been uploaded.
      </Outcome>
    );
  }
  if (message.outcome === "unverified") {
    return (
      <Outcome title="Could not be verified">
        An answer was written, but its quotes did not match your documents, so it is not shown. Try
        asking about something more specific.
      </Outcome>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      {message.parts.map((part, index) => (
        <div key={index} className="flex flex-col gap-3">
          <p className="whitespace-pre-wrap wrap-anywhere">{part.text}</p>
          {part.citations.map((citation, position) => (
            <Quote key={position} citation={citation} />
          ))}
          {part.source_deleted && (
            <p className="border-l-2 border-danger pl-4 text-sm text-muted">
              <strong className="font-medium text-danger">Source deleted.</strong> A document behind
              this statement was deleted, so it can no longer be fully checked.
            </p>
          )}
        </div>
      ))}
    </div>
  );
}

function Quote({ citation: { filename, page_number, quote } }: { citation: Citation }) {
  return (
    <figure className="flex flex-col gap-1 border-l-2 border-control pl-4">
      <blockquote className="font-quote whitespace-pre-wrap wrap-anywhere">
        <mark className="bg-marker box-decoration-clone text-foreground">{quote}</mark>
      </blockquote>
      <figcaption className="text-sm text-muted wrap-anywhere">
        {filename}
        {page_number !== null && `, page ${page_number}`}
      </figcaption>
    </figure>
  );
}

function Outcome({ title, children }: { title: string; children: string }) {
  return (
    <div className="rounded-md border border-border bg-panel p-4">
      <p className="font-medium">{title}</p>
      <p className="text-sm text-muted">{children}</p>
    </div>
  );
}
