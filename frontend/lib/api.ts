import type {
  AiProviderId,
  AiProviderSettings,
  AnalyticsReport,
  Answer,
  DocumentItem,
  ProcessingItem,
  Membership,
  Organization,
  Page,
  Project,
  SearchHit,
  Summary,
  SummaryContent,
  User,
} from "./types";

export class ApiError extends Error {
  status: number;
  detail: string;
  errors: Record<string, string[] | string>;

  constructor(status: number, detail: string, errors: Record<string, string[] | string> = {}) {
    super(detail);
    this.status = status;
    this.detail = detail;
    this.errors = errors;
  }
}

export function errorText(error: unknown, fallback: string) {
  if (error instanceof ApiError) {
    const extra = Object.values(error.errors).flat().filter(Boolean);
    return extra.length ? `${error.detail} ${extra.join(" ")}` : error.detail;
  }
  return fallback;
}

let organizationHeader = "";

export function setOrganizationHeader(value: string) {
  organizationHeader = value === "PA" || value === "HOMMEA" ? value : "";
}

function csrfToken(): string | null {
  if (typeof document === "undefined") return null;
  const parts = document.cookie.split(";").map((part) => part.trim());
  for (const part of parts) {
    if (part.startsWith("csrftoken=")) {
      return decodeURIComponent(part.slice("csrftoken=".length));
    }
  }
  return null;
}

export async function ensureCsrf() {
  await fetch("/api/auth/csrf", { credentials: "include", cache: "no-store" });
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const method = (init.method || "GET").toUpperCase();
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const token = csrfToken();
    if (token) headers.set("X-CSRFToken", token);
  }
  if (organizationHeader) headers.set("X-Organization", organizationHeader);
  const response = await fetch(path, { ...init, headers, credentials: "include", cache: "no-store" });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let data: { detail?: string; errors?: Record<string, string[] | string> } = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      throw new ApiError(
        response.status,
        response.status >= 500
          ? "The desk is waking up. Wait a moment and try again."
          : "The desk sent a response that could not be read.",
      );
    }
  }
  if (!response.ok) {
    throw new ApiError(response.status, data.detail || response.statusText || "Request failed.", data.errors || {});
  }
  return data as T;
}

export function me() {
  return api<User>("/api/auth/me");
}

export function processingFeed() {
  return api<{ results: ProcessingItem[] }>("/api/processing");
}

export function aiProvider() {
  return api<AiProviderSettings>("/api/ai/provider");
}

export function setAiProvider(provider: AiProviderId) {
  return api<AiProviderSettings>("/api/ai/provider", {
    method: "PUT",
    body: JSON.stringify({ provider }),
  });
}

export function login(username: string, password: string, organization?: Organization) {
  return api<User>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password, organization }),
  });
}

export function logout() {
  return api<{ detail: string }>("/api/auth/logout", { method: "POST" });
}

export async function users() {
  const collected: User[] = [];
  let next: string | null = "/api/users?page_size=100";
  while (next) {
    const page: Page<User> = await api<Page<User>>(next);
    collected.push(...(page.results || []));
    next = page.next ? (page.next.startsWith("?") ? `/api/users${page.next}` : page.next) : null;
  }
  return collected;
}

export function createUser(body: {
  username: string;
  password: string;
  role: User["role"];
  organization?: Organization;
}) {
  return api<User>("/api/users", { method: "POST", body: JSON.stringify(body) });
}

export function updateUser(
  id: number,
  body: { username?: string; password?: string; role?: User["role"]; organization?: Organization; is_active?: boolean },
) {
  return api<User>(`/api/users/${id}`, { method: "PATCH", body: JSON.stringify(body) });
}

export function deleteUser(id: number) {
  return api<void>(`/api/users/${id}`, { method: "DELETE" });
}

export function deleteProject(id: number) {
  return api<void>(`/api/projects/${id}`, { method: "DELETE" });
}

export function projects() {
  return api<Page<Project>>("/api/projects");
}

export function createProject(name: string, description: string) {
  return api<Project>("/api/projects", {
    method: "POST",
    body: JSON.stringify({ name, description }),
  });
}

export function project(id: number) {
  return api<Project>(`/api/projects/${id}`);
}

export function updateProject(id: number, body: { name?: string; description?: string }) {
  return api<Project>(`/api/projects/${id}`, { method: "PATCH", body: JSON.stringify(body) });
}

export function members(id: number) {
  return api<Page<Membership>>(`/api/projects/${id}/members`);
}

export function addMember(id: number, username: string) {
  return api<Membership>(`/api/projects/${id}/members`, {
    method: "POST",
    body: JSON.stringify({ username }),
  });
}

export function removeMember(projectId: number, userId: number) {
  return api<void>(`/api/projects/${projectId}/members/${userId}`, { method: "DELETE" });
}

export function documents(projectId: number) {
  return api<Page<DocumentItem>>(`/api/projects/${projectId}/documents`);
}

export function uploadDocuments(projectId: number, files: File[]) {
  const body = new FormData();
  files.forEach((file) => body.append("files", file));
  return api<{ results: Array<{ duplicate: boolean; document: DocumentItem }> }>(
    `/api/projects/${projectId}/documents`,
    { method: "POST", body },
  );
}

export function documentDetail(id: number) {
  return api<DocumentItem>(`/api/documents/${id}`);
}

export function documentSummary(id: number) {
  return api<Summary>(`/api/documents/${id}/summary`);
}

export function retryDocument(id: number) {
  return api<{ detail: string; document: DocumentItem }>(`/api/documents/${id}/retry`, { method: "POST" });
}

export function deleteDocument(id: number) {
  return api<void>(`/api/documents/${id}`, { method: "DELETE" });
}

export function reviewDocument(
  id: number,
  body: { action: "approve" } | { action: "correct"; corrections: SummaryContent },
) {
  return api<Summary>(`/api/documents/${id}/review`, { method: "PATCH", body: JSON.stringify(body) });
}

export function search(query: string, projectId?: number) {
  const params = new URLSearchParams({ q: query });
  if (projectId != null) params.set("project_id", String(projectId));
  return api<Page<SearchHit>>(`/api/search?${params.toString()}`);
}

export function ask(projectId: number, question: string) {
  return api<Answer>(`/api/projects/${projectId}/ask`, {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function analytics() {
  return api<AnalyticsReport>("/api/analytics");
}

export function askProjects(question: string) {
  return api<Answer>("/api/ask", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}
