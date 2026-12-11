type ProblemBody = {
  code?: string;
  detail?: string;
  status?: number;
};

export function problemDetail(error: unknown): string | null {
  const data = (error as { response?: { data?: unknown } } | null)?.response
    ?.data;
  if (data && typeof data === "object") {
    const problem = data as ProblemBody;
    if (problem.detail) {
      return problem.detail;
    }
  }
  return null;
}
