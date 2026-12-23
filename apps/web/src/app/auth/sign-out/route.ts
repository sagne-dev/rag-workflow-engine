import { NextResponse } from "next/server";
import { getSignOutUrl } from "@/lib/auth/oidc";
import { isFromOurPages } from "@/lib/auth/same-origin";
import { endSession } from "@/lib/auth/session";
import { getConfig } from "@/lib/config";

export async function POST(request: Request) {
  if (!isFromOurPages(request)) return new NextResponse(null, { status: 403 });
  const idToken = await endSession();
  let target = new URL("/", getConfig().WEB_ORIGIN);
  try {
    if (idToken) target = await getSignOutUrl(idToken);
  } catch {
    // The login server is unreachable. Our own session has ended all the same.
  }
  return NextResponse.redirect(target, 303);
}
