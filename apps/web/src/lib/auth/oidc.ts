import "server-only";
import * as oidc from "openid-client";
import { getConfig } from "@/lib/config";
import type { Tokens } from "./sessions";

const TIMEOUT_SECONDS = 8;

/** What must be remembered between leaving for the login page and coming back. */
export interface SignInAttempt {
  state: string;
  nonce: string;
  codeVerifier: string;
}

let discovered: Promise<oidc.Configuration> | undefined;

function getProvider(): Promise<oidc.Configuration> {
  const config = getConfig();
  discovered ??= oidc
    .discovery(new URL(config.AUTH_ISSUER_URL), config.AUTH_CLIENT_ID, config.AUTH_CLIENT_SECRET, undefined, {
      timeout: TIMEOUT_SECONDS,
      // The settings allow http only on this computer.
      execute: config.AUTH_ISSUER_URL.startsWith("http:") ? [oidc.allowInsecureRequests] : [],
    })
    .catch((error: unknown) => {
      discovered = undefined; // Try again next time.
      throw error;
    });
  return discovered;
}

const callbackUrl = () => `${getConfig().WEB_ORIGIN}/auth/callback`;

export async function startSignIn(): Promise<{ url: URL; attempt: SignInAttempt }> {
  const provider = await getProvider();
  const attempt = {
    state: oidc.randomState(),
    nonce: oidc.randomNonce(),
    codeVerifier: oidc.randomPKCECodeVerifier(),
  };
  const url = oidc.buildAuthorizationUrl(provider, {
    redirect_uri: callbackUrl(),
    scope: "openid profile email",
    state: attempt.state,
    nonce: attempt.nonce,
    code_challenge: await oidc.calculatePKCECodeChallenge(attempt.codeVerifier),
    code_challenge_method: "S256",
  });
  return { url, attempt };
}

/** Checks state, nonce, PKCE, and the ID token, and exchanges the code for tokens. */
export async function finishSignIn(query: string, attempt: SignInAttempt): Promise<Tokens> {
  const reply = await oidc.authorizationCodeGrant(
    await getProvider(),
    new URL(`${callbackUrl()}${query}`),
    {
      expectedState: attempt.state,
      expectedNonce: attempt.nonce,
      pkceCodeVerifier: attempt.codeVerifier,
      idTokenExpected: true,
    },
  );
  return toTokens(reply);
}

export async function renewTokens(refreshToken: string): Promise<Tokens | null> {
  try {
    return toTokens(await oidc.refreshTokenGrant(await getProvider(), refreshToken));
  } catch (error) {
    if (error instanceof oidc.ResponseBodyError && error.error === "invalid_grant") return null;
    throw error;
  }
}

export async function getSignOutUrl(idToken: string): Promise<URL> {
  return oidc.buildEndSessionUrl(await getProvider(), {
    id_token_hint: idToken,
    post_logout_redirect_uri: `${getConfig().WEB_ORIGIN}/`,
  });
}

function toTokens(reply: oidc.TokenEndpointResponse): Tokens {
  return {
    accessToken: reply.access_token,
    accessExpiresAt: Date.now() + (reply.expires_in ?? 60) * 1_000,
    refreshToken: reply.refresh_token,
    idToken: reply.id_token,
  };
}
