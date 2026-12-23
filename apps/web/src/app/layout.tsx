import type { Metadata } from "next";
import { connection } from "next/server";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Knowledge & Workflow Engine", template: "%s · Knowledge & Workflow Engine" },
  description: "Cited answers from your organization's documents.",
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // Every page is built per request, because each needs its own nonce (see src/proxy.ts).
  await connection();
  return (
    <html lang="en">
      <body className="min-h-dvh bg-background font-sans text-foreground antialiased">
        {children}
      </body>
    </html>
  );
}
