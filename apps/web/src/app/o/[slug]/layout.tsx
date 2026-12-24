import type { Metadata } from "next";
import Link from "next/link";
import { Navigation } from "@/components/layout/navigation";
import { SignOutButton } from "@/features/auth/sign-out-button";
import { getOrganizationForPage, listOrganizations } from "@/features/organizations/queries";
import { may } from "@/features/organizations/types";
import { countToDecide } from "@/features/workflows/queries";
import { forPage } from "@/lib/api-client/for-page";

export async function generateMetadata({ params }: LayoutProps<"/o/[slug]">): Promise<Metadata> {
  const { slug } = await params;
  const organization = (await forPage(listOrganizations())).find((item) => item.slug === slug);
  if (!organization) return {}; // The layout answers with "not found", under the general title.
  const { name } = organization;
  return { title: { default: name, template: `%s · ${name}` } };
}

export default async function OrganizationLayout({ children, params }: LayoutProps<"/o/[slug]">) {
  const organization = await getOrganizationForPage((await params).slug);
  const base = `/o/${organization.slug}`;
  const toDecide = may(organization, "workflows:approve")
    ? await forPage(countToDecide(organization.id))
    : 0;
  const links = [
    { href: `${base}/chat`, label: "Chat" },
    { href: `${base}/documents`, label: "Documents" },
    ...(may(organization, "workflows:request")
      ? [{ href: `${base}/requests`, label: "Requests", waiting: toDecide }]
      : []),
    ...(may(organization, "members:view") ? [{ href: `${base}/members`, label: "Members" }] : []),
    ...(may(organization, "usage:view") ? [{ href: `${base}/usage`, label: "Usage" }] : []),
    { href: `${base}/settings`, label: "Settings" },
  ];
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-background focus:p-3"
      >
        Skip to content
      </a>
      <header className="border-b border-border px-4 pt-3 sm:px-6">
        <div className="flex items-center justify-between gap-4">
          <p className="min-w-0 truncate font-semibold">{organization.name}</p>
          <div className="flex shrink-0 items-center gap-3 text-sm">
            <Link href="/" className="text-muted underline-offset-4 hover:underline">
              Organizations
            </Link>
            <SignOutButton />
          </div>
        </div>
        <Navigation links={links} />
      </header>
      <main id="content" className="flex flex-1 flex-col">
        {children}
      </main>
    </div>
  );
}
