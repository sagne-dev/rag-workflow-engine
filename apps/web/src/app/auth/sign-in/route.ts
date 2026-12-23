import { redirect } from "next/navigation";
import type { NextRequest } from "next/server";
import { writeAttempt } from "@/lib/auth/cookies";
import { startSignIn } from "@/lib/auth/oidc";
import { safeReturnPath } from "@/lib/auth/return-path";

export async function GET(request: NextRequest) {
  let target: string;
  try {
    const { url, attempt } = await startSignIn();
    await writeAttempt(attempt, safeReturnPath(request.nextUrl.searchParams.get("return_to")));
    target = url.href;
  } catch (error) {
    console.error("Sign-in could not start:", error instanceof Error ? error.name : "unknown");
    target = "/?problem=unavailable";
  }
  redirect(target); // Works by throwing, so it must stay outside the try block.
}
