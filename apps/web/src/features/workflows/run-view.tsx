import type { ReactNode } from "react";
import { LocalTime } from "@/components/ui/local-time";
import { describeDestination } from "@/features/integrations/types";
import { statusClass } from "./run-list";
import { describeRunFailure, nameOf, type Run, STATUS_LABELS } from "./types";

/** One request: how it stands, who decided, and exactly what is sent where. */
export function RunView({ run, userId }: { run: Run; userId: string }) {
  const { ticket, status, decided_by, decided_at } = run;
  return (
    <>
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold wrap-anywhere">{run.title}</h1>
        <p className={`font-medium ${statusClass(status)}`}>{STATUS_LABELS[status]}</p>
        <p className="text-sm">
          <Explanation run={run} userId={userId} />
        </p>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
        <Fact label="Requested">
          <LocalTime value={run.created_at} /> by {nameOf(run.requested_by, userId)}
        </Fact>
        {decided_by && decided_at && (
          <Fact label={status === "rejected" ? "Rejected" : "Approved"}>
            <LocalTime value={decided_at} /> by {nameOf(decided_by, userId)}
          </Fact>
        )}
        <Fact label="Destination">{describeDestination(run.destination)}</Fact>
        {run.external_id && (
          <Fact label="Ticket">
            {run.external_url ? (
              <a
                href={run.external_url}
                target="_blank"
                rel="noreferrer"
                className="text-accent underline underline-offset-4"
              >
                {run.external_id} (opens in a new tab)
              </a>
            ) : (
              run.external_id
            )}
          </Fact>
        )}
      </dl>
      <section aria-labelledby="content" className="flex flex-col gap-3">
        <h2 id="content" className="text-lg font-semibold">
          {status === "succeeded" ? "What was sent" : "What is sent"}
        </h2>
        <div className="flex flex-col gap-3 rounded-md border border-border bg-panel p-4 text-sm">
          <p className="font-medium wrap-anywhere">{ticket.title}</p>
          <p className="wrap-anywhere whitespace-pre-wrap">{ticket.body}</p>
          {ticket.labels.length > 0 && (
            <p className="text-muted">Labels: {ticket.labels.join(", ")}</p>
          )}
        </div>
        {run.destination.provider === "github" && (
          <p className="text-sm text-muted">
            A reference number that GitHub does not display is added, so that the ticket can be found
            again if the connection breaks.
          </p>
        )}
      </section>
    </>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted">{label}</dt>
      <dd className="wrap-anywhere">{children}</dd>
    </>
  );
}

function Explanation({ run, userId }: { run: Run; userId: string }) {
  switch (run.status) {
    case "waiting":
      return (
        <>
          {run.requested_by.id === userId
            ? "Someone else has to approve it: an owner, or an admin who is allowed to."
            : "Nothing is sent until someone approves it."}{" "}
          It expires on <LocalTime value={run.expires_at} />.
        </>
      );
    case "queued":
    case "running":
      return "This usually takes a few seconds. If the other service is busy, it takes longer.";
    case "succeeded":
      return run.destination.provider === "fake"
        ? "This was practice. Nothing left this app."
        : "The ticket exists.";
    case "failed":
      return `${describeRunFailure(run.error_code)} No ticket was created.`;
    case "unclear":
      return "The connection broke while sending, so the ticket may or may not exist. An owner or admin can check again.";
    case "rejected":
    case "cancelled":
      return "Nothing was sent.";
    case "expired":
      return "Nobody decided in time. Nothing was sent.";
  }
}
