import "server-only";

import { connection } from "next/server";

export class ApiError extends Error {
  readonly status: number;
  readonly path: string;
  readonly detail: string | null;

  constructor(status: number, path: string, detail: string | null = null) {
    super(detail ?? `API ${path} returned ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.path = path;
    this.detail = detail;
  }
}

function apiBase(): string {
  const base = process.env.SUPPLYCHAIN_API_URL;
  if (!base) {
    throw new Error("SUPPLYCHAIN_API_URL is not set");
  }
  return base.replace(/\/$/, "");
}

function apiToken(): string {
  const token = process.env.SUPPLYCHAIN_API_TOKEN;
  if (!token) {
    throw new Error("SUPPLYCHAIN_API_TOKEN is not set");
  }
  return token;
}

export async function apiGet<T>(path: string): Promise<T> {
  await connection();
  const response = await fetch(`${apiBase()}${path}`, {
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${apiToken()}`,
    },
    cache: "no-store",
  });
  if (!response.ok) {
    let detail: string | null = null;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string" && body.detail.trim()) {
        detail = body.detail.trim();
      }
    } catch {
      detail = null;
    }
    throw new ApiError(response.status, path, detail);
  }
  return (await response.json()) as T;
}
