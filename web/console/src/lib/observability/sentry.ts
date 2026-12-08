import * as Sentry from "@sentry/nextjs";

export const SENTRY_DISABLED_MESSAGE =
  "SENTRY_DSN is not set: error tracking is disabled";

export type SentryEnvironment = {
  [name: string]: string | undefined;
};

export function initSentryServer(
  env: SentryEnvironment = process.env,
): boolean {
  const dsn = env.SENTRY_DSN?.trim();
  if (!dsn) {
    if (env.NODE_ENV === "production") {
      console.error(SENTRY_DISABLED_MESSAGE);
    }
    return false;
  }

  Sentry.init({
    dsn,
    environment: env.SENTRY_ENVIRONMENT || undefined,
    release: env.SENTRY_RELEASE || undefined,
    tracesSampleRate: 0,
    dataCollection: {
      userInfo: false,
      cookies: false,
      httpHeaders: false,
      httpBodies: [],
      urlQueryParams: false,
      graphQL: { document: false, variables: false },
      genAI: { inputs: false, outputs: false },
      mcp: { inputs: false, outputs: false },
      databaseQueryData: false,
      queues: false,
      stackFrameVariables: false,
    },
  });
  return true;
}
