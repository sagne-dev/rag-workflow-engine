import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { KeepCurrent } from "@/components/keep-current";
import { buttonClass } from "@/components/ui/button";
import { Pagination } from "@/components/ui/pagination";
import { getCurrentUser } from "@/features/auth/current-user";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { may } from "@/features/organizations/types";
import { listActions, listRuns, RUNS_PER_PAGE } from "@/features/workflows/queries";
import { RunList } from "@/features/workflows/run-list";
import { isOnItsWay, type RunView, runViewSchema } from "@/features/workflows/types";
import { forPage, signInPath } from "@/lib/api-client/for-page";
import { pageNumber, single } from "@/lib/search-params";

export const metadata: Metadata = { title: "Requests" };

const VIEW_LABELS: Record<RunView, string> = {
  mine: "Yours",
  to_decide: "Waiting for you",
  all: "All",
};

const EMPTY: Record<RunView, string> = {
  mine: "You have not requested anything yet.",
  to_decide: "Nothing is waiting for your decision.",
  all: "Nobody has requested anything yet.",
};

export default async function RequestsPage({ params, searchParams }: PageProps<"/o/[slug]/requests">) {
  const organization = await getOrganizationForPage((await params).slug);
  if (!may(organization, "workflows:request")) notFound();
  const user = (await getCurrentUser()) ?? redirect(await signInPath());
  const views: RunView[] = [
    "mine",
    ...(may(organization, "workflows:approve") ? (["to_decide"] as const) : []),
    ...(may(organization, "workflows:view_all") ? (["all"] as const) : []),
  ];
  const query = await searchParams;
  const wanted = runViewSchema.safeParse(single(query.view)).data;
  const view = wanted && views.includes(wanted) ? wanted : "mine";
  const page = pageNumber(query.page);
  const [actions, runs] = await forPage(
    Promise.all([listActions(organization.id), listRuns(organization.id, view, page)]),
  );
  const base = `/o/${organization.slug}`;
  const href = (toView: RunView, toPage = 1) => {
    const next = new URLSearchParams({
      ...(toView !== "mine" && { view: toView }),
      ...(toPage > 1 && { page: String(toPage) }),
    });
    return `${base}/requests${next.size ? `?${next}` : ""}`;
  };
  const ready = actions.filter(({ destination }) => destination);

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-semibold">Requests</h1>
      {ready.length > 0 ? (
        <ul aria-label="What you can request" className="flex flex-col gap-4">
          {ready.map(({ key, name, description }) => (
            <li key={key} className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <Link href={`${base}/requests/new/${key}`} className={buttonClass()}>
                {name}
              </Link>
              <p className="text-sm text-muted">{description}</p>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm">
          {may(organization, "workflows:configure") ? (
            <>
              Nothing can be requested yet.{" "}
              <Link href={`${base}/settings`} className="text-accent underline underline-offset-4">
                Set up a connection
              </Link>{" "}
              first.
            </>
          ) : (
            "Nothing can be requested yet. An owner or admin has to set up a connection first."
          )}
        </p>
      )}
      {views.length > 1 && (
        <nav aria-label="Which requests" className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
          {views.map((option) => (
            <Link
              key={option}
              href={href(option)}
              aria-current={option === view ? "true" : undefined}
              className={
                option === view
                  ? "font-medium underline underline-offset-8"
                  : "text-muted hover:text-foreground"
              }
            >
              {VIEW_LABELS[option]}
            </Link>
          ))}
        </nav>
      )}
      {runs.items.length > 0 ? (
        <RunList runs={runs.items} slug={organization.slug} userId={user.id} />
      ) : (
        <p className="py-6 text-muted">{page > 1 ? "There are no more requests." : EMPTY[view]}</p>
      )}
      <Pagination
        page={page}
        perPage={RUNS_PER_PAGE}
        total={runs.total}
        href={(toPage) => href(view, toPage)}
      />
      {runs.items.some(({ status }) => isOnItsWay(status)) && <KeepCurrent />}
    </div>
  );
}
