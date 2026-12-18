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

async function apiSend<T>(path: string, init: RequestInit): Promise<T> {
  await connection();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  headers.set("Authorization", `Bearer ${apiToken()}`);
  const response = await fetch(`${apiBase()}${path}`, {
    ...init,
    headers,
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

export function apiGet<T>(path: string): Promise<T> {
  return apiSend<T>(path, { method: "GET" });
}

export function apiPost<T>(path: string, body: unknown): Promise<T> {
  return apiSend<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
