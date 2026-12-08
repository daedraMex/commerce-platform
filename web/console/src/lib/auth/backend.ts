const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

interface RuntimeEnvironment {
  NODE_ENV?: string;
  API_BASE_URL?: string;
  NEXT_PUBLIC_API_MOCKING?: string;
}

function configuredApiBaseUrl(env: RuntimeEnvironment): string | undefined {
  const value = env.API_BASE_URL?.trim();
  return value ? value.replace(/\/$/, "") : undefined;
}

function isProductionServer(env: RuntimeEnvironment): boolean {
  return (
    env.NODE_ENV === "production" &&
    env.NEXT_PUBLIC_API_MOCKING !== "enabled"
  );
}

function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export function apiBaseUrl(env: RuntimeEnvironment = process.env): string {
  const configured = configuredApiBaseUrl(env);

  if (configured === undefined) {
    if (isProductionServer(env)) {
      throw new Error(
        "API_BASE_URL is required in production; refusing to start without an http or https URL.",
      );
    }
    return DEFAULT_API_BASE_URL;
  }

  if (isProductionServer(env) && !isHttpUrl(configured)) {
    throw new Error(
      "API_BASE_URL is invalid in production; refusing to start without an http or https URL.",
    );
  }

  return configured;
}

function backendUrl(path: string): string {
  return `${apiBaseUrl()}${path}`;
}

function jsonHeaders(accessToken?: string): HeadersInit {
  return {
    "content-type": "application/json",
    accept: "application/json",
    ...(accessToken ? { authorization: `Bearer ${accessToken}` } : {}),
  };
}

export function requestTokenPair(
  email: string,
  password: string,
): Promise<Response> {
  return fetch(backendUrl("/api/v1/auth/token/"), {
    method: "POST",
    headers: jsonHeaders(),
    body: JSON.stringify({ email, password }),
    cache: "no-store",
  });
}

export function requestRefresh(refreshToken: string): Promise<Response> {
  return fetch(backendUrl("/api/v1/auth/token/refresh/"), {
    method: "POST",
    headers: jsonHeaders(),
    body: JSON.stringify({ refresh: refreshToken }),
    cache: "no-store",
  });
}

export function requestMe(accessToken: string): Promise<Response> {
  return fetch(backendUrl("/api/v1/me/"), {
    method: "GET",
    headers: jsonHeaders(accessToken),
    cache: "no-store",
  });
}

export function requestLogout(
  refreshToken: string,
  accessToken: string,
): Promise<Response> {
  return fetch(backendUrl("/api/v1/auth/logout/"), {
    method: "POST",
    headers: jsonHeaders(accessToken),
    body: JSON.stringify({ refresh: refreshToken }),
    cache: "no-store",
  });
}
