type FieldError = {
  field?: string;
  code?: string;
  detail?: string;
};

type ProblemBody = {
  code?: string;
  detail?: string;
  status?: number;
  errors?: FieldError[];
};

function errorDetails(problem: ProblemBody): string[] {
  if (!Array.isArray(problem.errors)) {
    return [];
  }
  return problem.errors
    .map((error) =>
      typeof error?.detail === "string" ? error.detail.trim() : "",
    )
    .filter((detail) => detail.length > 0);
}

export function problemDetail(error: unknown): string | null {
  const data = (error as { response?: { data?: unknown } } | null)?.response
    ?.data;
  if (data && typeof data === "object") {
    const problem = data as ProblemBody;
    const details = errorDetails(problem);
    if (details.length > 0) {
      return details.join(" ");
    }
    if (problem.detail) {
      return problem.detail;
    }
  }
  return null;
}
