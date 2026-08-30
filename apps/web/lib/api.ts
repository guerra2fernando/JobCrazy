const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type BoardConfig = { source: string; board_token: string };
export type SearchConfig = {
  enabled: boolean;
  use_serpapi: boolean;
  use_duckduckgo: boolean;
  use_google_cse: boolean;
  keyword_override: string | null;
  max_results: number;
};
export type DiscoverySettings = {
  user_id: string;
  board_configs: BoardConfig[];
  search_config: SearchConfig;
  schedule_hours: number | null;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit = {}, retried = false): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });

  if (res.status === 401 && !retried) {
    const refreshRes = await fetch(`${BASE}/auth/refresh`, { method: "POST", credentials: "include" });
    if (refreshRes.ok) return request<T>(path, init, true);
    if (typeof window !== "undefined") window.location.href = "/login";
    throw new ApiError(401, "Session expired");
  }

  if (!res.ok) {
    let detail = res.statusText;
    try { const b = await res.json(); detail = b.detail ?? detail; } catch {}
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const auth = {
  register: (d: { email: string; password: string; full_name: string }) =>
    request<{ id: string; email: string; full_name: string; is_active: boolean; created_at: string }>("/auth/register", { method: "POST", body: JSON.stringify(d) }),
  login: (d: { email: string; password: string }) =>
    request<{ id: string; email: string; full_name: string; is_active: boolean; created_at: string }>("/auth/login", { method: "POST", body: JSON.stringify(d) }),
  logout: () => request<{ status: string }>("/auth/logout", { method: "POST" }),
  me: () => request<{ id: string; email: string; full_name: string; is_active: boolean; created_at: string }>("/auth/me"),
  forgotPassword: (email: string) =>
    request<{ status: string; message: string }>("/auth/forgot-password", { method: "POST", body: JSON.stringify({ email }) }),
  resetPassword: (token: string, new_password: string) =>
    request<{ status: string; message: string }>("/auth/reset-password", { method: "POST", body: JSON.stringify({ token, new_password }) }),
};

export const jobs = {
  list: (p?: { page?: number; page_size?: number; status?: string; source?: string; is_remote?: boolean; keyword?: string }) => {
    const q = new URLSearchParams();
    if (p?.page) q.set("page", String(p.page));
    if (p?.page_size) q.set("page_size", String(p.page_size));
    if (p?.status) q.set("status", p.status);
    if (p?.source) q.set("source", p.source);
    if (p?.is_remote != null) q.set("is_remote", String(p.is_remote));
    if (p?.keyword) q.set("keyword", p.keyword);
    return request<{ jobs: unknown[]; total: number; page: number; page_size: number; has_more: boolean }>(`/api/v1/jobs?${q}`);
  },
  get: (id: string) => request<unknown>(`/api/v1/jobs/${id}`),
  stats: () => request<{ total: number; by_status: Record<string, number>; by_source: Record<string, number>; discovered_today: number }>("/api/v1/jobs/stats"),
  discover: (dry_run = false) => request<{ status: string; message: string }>("/api/v1/jobs/discover", { method: "POST", body: JSON.stringify({ dry_run }) }),
  getScore: (id: string) => request<unknown>(`/api/v1/jobs/${id}/score`),
  score: (id: string) => request<unknown>(`/api/v1/jobs/${id}/score`, { method: "POST" }),
};

export const applications = {
  list: (p?: { page?: number; page_size?: number; status?: string }) => {
    const q = new URLSearchParams();
    if (p?.page) q.set("page", String(p.page));
    if (p?.page_size) q.set("page_size", String(p.page_size));
    if (p?.status) q.set("status", p.status);
    return request<{ applications: unknown[]; total: number; page: number; page_size: number; has_more: boolean }>(`/api/v1/applications?${q}`);
  },
  get: (id: string) => request<unknown>(`/api/v1/applications/${id}`),
  prepare: (job_id: string) => request<unknown>("/api/v1/applications/prepare", { method: "POST", body: JSON.stringify({ job_id }) }),
};

export const profileApi = {
  get: () => request<unknown>("/api/v1/profile/me"),
  update: (data: unknown) => request<unknown>("/api/v1/profile/me", { method: "PUT", body: JSON.stringify(data) }),
  exportCanonical: () => request<{ s3_uri: string; user_id: string }>("/api/v1/profile/me/export", { method: "POST" }),
  uploadResume: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return fetch(`${BASE}/api/v1/profile/upload-resume`, {
      method: "POST",
      credentials: "include",
      body: form,
    }).then(async (res) => {
      if (!res.ok) {
        let detail = res.statusText;
        try { const b = await res.json(); detail = b.detail ?? detail; } catch {}
        throw new ApiError(res.status, detail);
      }
      return res.json() as Promise<{ parsed: unknown; warnings: string[] }>;
    });
  },
};

export const settingsApi = {
  getDiscovery: () => request<DiscoverySettings>("/api/v1/settings/discovery"),
  updateDiscovery: (data: DiscoverySettings) =>
    request<DiscoverySettings>("/api/v1/settings/discovery", { method: "PUT", body: JSON.stringify(data) }),
};

export const review = {
  list: () => request<unknown[]>("/api/v1/review"),
  resolve: (id: string, answer: string, remember_for_future = true) =>
    request<unknown>(`/api/v1/review/${id}/resolve`, { method: "POST", body: JSON.stringify({ answer, remember_for_future }) }),
  skip: (id: string) => request<unknown>(`/api/v1/review/${id}/skip`, { method: "POST" }),
};
