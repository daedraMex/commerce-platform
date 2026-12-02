import * as Sentry from "@sentry/nextjs";

export const onRequestError = Sentry.captureRequestError;

export async function register(): Promise<void> {
  if (process.env.NEXT_RUNTIME !== "nodejs") {
    return;
  }

  await import("./sentry.server.config");

  if (process.env.NEXT_PUBLIC_API_MOCKING !== "enabled") {
    return;
  }

  const { server } = await import("./mocks/server");

  server.listen({ onUnhandledFrame: "bypass" });
}
