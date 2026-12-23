import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { KeepCurrent } from "@/components/keep-current";
import { getCurrentUser } from "@/features/auth/current-user";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { may } from "@/features/organizations/types";
import { getRun } from "@/features/workflows/queries";
import { RunSteps } from "@/features/workflows/run-steps";
import { RunView } from "@/features/workflows/run-view";
import { isOnItsWay } from "@/features/workflows/types";
import { forPage, signInPath } from "@/lib/api-client/for-page";

export const metadata: Metadata = { title: "Request" };

export default async function RequestPage({ params }: PageProps<"/o/[slug]/requests/[run]">) {
  const { slug, run: id } = await params;
  const organization = await getOrganizationForPage(slug);
  if (!may(organization, "workflows:request")) notFound();
  const user = (await getCurrentUser()) ?? redirect(await signInPath());
  const run = await forPage(getRun(organization.id, id));
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 px-4 py-8 sm:px-6">
      <Link
        href={`/o/${organization.slug}/requests`}
        className="self-start text-sm text-accent underline underline-offset-4"
      >
        All requests
      </Link>
      <RunView run={run} userId={user.id} />
      <RunSteps slug={organization.slug} run={run} />
      {isOnItsWay(run.status) && <KeepCurrent />}
    </div>
  );
}
