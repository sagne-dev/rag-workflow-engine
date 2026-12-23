import type { Metadata } from "next";
import { ConnectionList } from "@/features/integrations/connection-list";
import { GitHubForm } from "@/features/integrations/github-form";
import { PracticeButton } from "@/features/integrations/practice-button";
import { listIntegrations } from "@/features/integrations/queries";
import { LeaveButton } from "@/features/organizations/leave-button";
import { getOrganizationForPage } from "@/features/organizations/queries";
import { RenameForm } from "@/features/organizations/rename-form";
import { may, type Organization, ROLE_LABELS } from "@/features/organizations/types";
import { ActionSettingsForm } from "@/features/workflows/action-settings-form";
import { listActions } from "@/features/workflows/queries";
import { forPage } from "@/lib/api-client/for-page";

export const metadata: Metadata = { title: "Settings" };

export default async function SettingsPage({ params }: PageProps<"/o/[slug]/settings">) {
  const organization = await getOrganizationForPage((await params).slug);
  const { name, slug, role } = organization;
  return (
    <div className="mx-auto flex w-full max-w-xl flex-col gap-10 px-4 py-8 sm:px-6">
      <div className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold">Settings</h1>
        {may(organization, "tenant:update") && <RenameForm slug={slug} name={name} />}
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
          <dt className="text-muted">Web address</dt>
          <dd className="wrap-anywhere">{slug}</dd>
          <dt className="text-muted">Your role</dt>
          <dd>{ROLE_LABELS[role]}</dd>
        </dl>
      </div>
      {may(organization, "workflows:configure") && <Workflows organization={organization} />}
      <section aria-labelledby="leave" className="flex flex-col items-start gap-3">
        <h2 id="leave" className="text-lg font-semibold">
          Leave this organization
        </h2>
        <p className="text-sm text-muted">
          An organization always keeps at least one owner. As the only owner, make someone else an
          owner first.
        </p>
        <LeaveButton slug={slug} name={name} />
      </section>
    </div>
  );
}

async function Workflows({ organization }: { organization: Organization }) {
  const { id, slug } = organization;
  const [connections, actions] = await forPage(Promise.all([listIntegrations(id), listActions(id)]));
  const mayPractice =
    connections.available_providers.includes("fake") &&
    !connections.items.some(({ provider }) => provider === "fake");
  return (
    <section aria-labelledby="requests" className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h2 id="requests" className="text-lg font-semibold">
          Requests and connections
        </h2>
        <p className="text-sm text-muted">
          Connect another service, then choose where each request leads.
        </p>
      </div>
      <ConnectionList slug={slug} items={connections.items} />
      {connections.available_providers.includes("github") && <GitHubForm slug={slug} />}
      {mayPractice && <PracticeButton slug={slug} />}
      {actions.map((action) => (
        <ActionSettingsForm
          key={action.key}
          slug={slug}
          action={action}
          connections={connections.items}
          maySetApprovers={may(organization, "workflows:set_approvers")}
        />
      ))}
    </section>
  );
}
