import { redirect } from "next/navigation";

export default async function OrganizationPage({ params }: PageProps<"/o/[slug]">) {
  redirect(`/o/${encodeURIComponent((await params).slug)}/chat`);
}
