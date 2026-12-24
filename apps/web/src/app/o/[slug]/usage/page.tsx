import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { formatSize } from "@/features/documents/types";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { may } from "@/features/organizations/types";
import { BudgetView } from "@/features/usage/budget-view";
import { DayChart } from "@/features/usage/day-chart";
import { formatCount, formatMonth, formatTotal } from "@/features/usage/format";
import { currentMonth, everyDay, monthToShow, neighbors } from "@/features/usage/months";
import { getUsage } from "@/features/usage/queries";
import { DayTable, ModelTable } from "@/features/usage/usage-tables";
import { forPage } from "@/lib/api-client/for-page";
import { single } from "@/lib/search-params";

export const metadata: Metadata = { title: "Usage" };

export default async function UsagePage({ params, searchParams }: PageProps<"/o/[slug]/usage">) {
  const organization = await getOrganizationForPage((await params).slug);
  if (!may(organization, "usage:view")) notFound();
  const month = monthToShow(single((await searchParams).month));
  const usage = await forPage(getUsage(organization.id, month));
  const { previous, next } = neighbors(month);
  const { storage } = usage;
  const href = (to: string) => `/o/${organization.slug}/usage?month=${to}`;

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-10 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h1 className="text-2xl font-semibold">Usage in {formatMonth(month)}</h1>
        <nav aria-label="Month" className="flex gap-4 text-sm">
          {previous && <MonthLink href={href(previous)}>{formatMonth(previous)}</MonthLink>}
          {next && <MonthLink href={href(next)}>{formatMonth(next)}</MonthLink>}
        </nav>
      </div>

      <section aria-labelledby="cost" className="flex flex-col gap-4">
        <h2 id="cost" className="text-lg font-semibold">
          AI cost
        </h2>
        {month === currentMonth() ? (
          <BudgetView usage={usage} />
        ) : (
          <p className="text-3xl font-semibold">{formatTotal({ ...usage, cost_usd: usage.spent_usd })}</p>
        )}
        {usage.unpriced_calls > 0 && (
          <p className="text-sm">
            The price of {formatCount(usage.unpriced_calls)} calls is unknown, so they are missing
            from the total.
          </p>
        )}
        <p className="text-sm text-muted">
          Costs are estimates from the AI providers’ price lists. Months and days follow UTC.
        </p>
      </section>

      <section aria-labelledby="days" className="flex flex-col gap-4">
        <h2 id="days" className="text-lg font-semibold">
          Use per day
        </h2>
        {usage.days.length > 0 ? (
          <>
            <DayChart days={everyDay(month, usage.days)} />
            <details>
              <summary className="w-fit text-sm text-muted">Show as a table</summary>
              <div className="pt-3">
                <DayTable days={usage.days} />
              </div>
            </details>
          </>
        ) : (
          <p className="text-muted">AI was not used in this month.</p>
        )}
      </section>

      {usage.models.length > 0 && (
        <section aria-labelledby="types" className="flex flex-col gap-4">
          <h2 id="types" className="text-lg font-semibold">
            What it was used for
          </h2>
          <ModelTable models={usage.models} />
        </section>
      )}

      <section aria-labelledby="storage" className="flex flex-col gap-2">
        <h2 id="storage" className="text-lg font-semibold">
          Storage now
        </h2>
        <p>
          {formatSize(storage.used_bytes)} of {formatSize(storage.limit_bytes)}, and{" "}
          {formatCount(storage.documents)} of {formatCount(storage.document_limit)} documents.
        </p>
      </section>
    </div>
  );
}

function MonthLink({ href, children }: { href: string; children: string }) {
  return (
    <Link href={href} className="text-accent underline underline-offset-4">
      {children}
    </Link>
  );
}
