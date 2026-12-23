import type { SystemStatus } from "./get-system-status";

const LABELS: Record<string, string> = {
  api: "API",
  database: "Database",
  redis: "Redis",
};

export function SystemStatusView({ status }: { status: SystemStatus }) {
  const rows = Object.entries(
    status.api === "ok" ? { api: status.api, ...status.checks } : { api: status.api },
  );
  return (
    <section aria-labelledby="system-status" className="mt-10">
      <h2 id="system-status" className="font-medium">
        System status
      </h2>
      <dl className="mt-3 divide-y divide-border border-y border-border">
        {rows.map(([name, state]) => (
          <div key={name} className="flex justify-between py-3">
            <dt>{LABELS[name] ?? name}</dt>
            <dd className={state === "ok" ? "text-muted" : "font-semibold"}>
              {state === "ok" ? "Running" : "Unavailable"}
            </dd>
          </div>
        ))}
      </dl>
      {status.api === "unavailable" && (
        <p className="mt-3 text-muted">
          Start the backend with <code>docker compose up</code>, then reload.
        </p>
      )}
    </section>
  );
}
