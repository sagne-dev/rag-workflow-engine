import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { describeDestination } from "@/features/integrations/types";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { may } from "@/features/organizations/types";
import { listActions } from "@/features/workflows/queries";
import { ReportProblemForm } from "@/features/workflows/report-problem-form";
import type { ActionKey } from "@/features/workflows/types";
import { forPage } from "@/lib/api-client/for-page";

export const metadata: Metadata = { title: "New request" };

/** Every action has its own form. */
const FORMS: Record<ActionKey, typeof ReportProblemForm> = { report_problem: ReportProblemForm };

export default async function NewRequestPage({
  params,
}: PageProps<"/o/[slug]/requests/new/[action]">) {
  const { slug, action: key } = await params;
  const organization = await getOrganizationForPage(slug);
  if (!may(organization, "workflows:request")) notFound();
  const action = (await forPage(listActions(organization.id))).find((item) => item.key === key);
  if (!action?.destination) notFound();
  const Form = FORMS[action.key];
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 px-4 py-8 sm:px-6">
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold">{action.name}</h1>
        <p className="text-sm text-muted wrap-anywhere">
          {action.description} Destination: {describeDestination(action.destination)}.
        </p>
      </div>
      <Form slug={organization.slug} approvalRequired={action.approval_required} />
    </div>
  );
}
