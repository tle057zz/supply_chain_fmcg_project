import { ApiError } from "@/lib/api";

export function queryText(url: URL, name: string): string | undefined {
  const text = url.searchParams.get(name)?.trim();
  return text ? text : undefined;
}

export function queryDate(url: URL, name: string): string | undefined {
  const text = queryText(url, name);
  if (!text || !/^\d{4}-\d{2}-\d{2}$/.test(text)) {
    return undefined;
  }
  return text;
}

export function queryOffset(url: URL): number {
  const text = queryText(url, "offset");
  const parsed = text ? Number(text) : 0;
  if (!Number.isInteger(parsed) || parsed < 0) {
    return 0;
  }
  return parsed;
}

export function dashboardError(error: unknown, fallback: string): Response {
  if (error instanceof ApiError) {
    return Response.json(
      { detail: error.detail ?? fallback },
      { status: error.status },
    );
  }
  return Response.json({ detail: fallback }, { status: 503 });
}
