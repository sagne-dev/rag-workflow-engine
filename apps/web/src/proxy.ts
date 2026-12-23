import { NextResponse, type NextRequest } from "next/server";
import { getConfig, usesHttps } from "@/lib/config";
import { PATH_HEADER } from "@/lib/auth/path-header";

/** Adds a strict content policy to every page. Access is checked by the pages themselves. */
export function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const policy = contentPolicy(nonce);
  const headers = new Headers(request.headers);
  headers.set("Content-Security-Policy", policy); // Next.js takes the nonce from here.
  headers.set(PATH_HEADER, `${request.nextUrl.pathname}${request.nextUrl.search}`);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", policy);
  if (usesHttps()) response.headers.set("Strict-Transport-Security", "max-age=31536000");
  return response;
}

function contentPolicy(nonce: string): string {
  const development = process.env.NODE_ENV === "development";
  // Browsers also apply form-action to the redirect that follows signing out.
  const loginServer = new URL(getConfig().AUTH_ISSUER_URL).origin;
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${development ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' ${development ? "'unsafe-inline'" : `'nonce-${nonce}'`}`,
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'none'",
    `form-action 'self' ${loginServer}`,
    "frame-ancestors 'none'",
    ...(usesHttps() ? ["upgrade-insecure-requests"] : []),
  ].join("; ");
}

export const config = {
  // Not /api: the proxy buffers request bodies and cuts them off at 10 MB, which would
  // damage uploads.
  matcher: ["/((?!api/|_next/static|_next/image|favicon.ico).*)"],
};
