import type { Block, Comparison, Conversation, DocumentInfo, Message, Verification } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** A random per-browser token keeps each visitor's workspace private. No login. */
function sessionToken(): string {
  let token = localStorage.getItem("clauselens.session");
  if (!token) {
    const bytes = crypto.getRandomValues(new Uint8Array(32));
    token = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    localStorage.setItem("clauselens.session", token);
  }
  return token;
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("X-Session-Token", sessionToken());
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new Error("Cannot reach the server. It may be starting up; try again shortly.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`);
  }
  return response;
}

/** Uploaded files never change, so reopening one should not download it again. */
const files = new Map<string, Promise<ArrayBuffer>>();

function cachedFile(id: string): Promise<ArrayBuffer> {
  let found = files.get(id);
  if (!found) {
    found = request(`/api/documents/${id}/file`).then((response) => response.arrayBuffer());
    found.catch(() => files.delete(id));
    files.set(id, found);
    if (files.size > 4) files.delete(files.keys().next().value!);
  }
  return found;
}

export const api = {
  list: async (): Promise<DocumentInfo[]> => (await request("/api/documents")).json(),
  upload: async (file: File): Promise<DocumentInfo> => {
    const form = new FormData();
    form.append("file", file);
    return (await request("/api/documents", { method: "POST", body: form })).json();
  },
  remove: async (id: string) => {
    await request(`/api/documents/${id}`, { method: "DELETE" });
  },
  file: (id: string): Promise<ArrayBuffer> => cachedFile(id),
  blocks: async (id: string): Promise<Block[]> => (await request(`/api/documents/${id}/blocks`)).json(),
  verifyQuote: async (id: string, quote: string): Promise<Verification> =>
    (
      await request(`/api/documents/${id}/verify-quote`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ quote }),
      })
    ).json(),
  compare: async (old_id: string, new_id: string): Promise<Comparison> =>
    (await request("/api/compare", json({ old_id, new_id }))).json(),
  conversations: async (): Promise<Conversation[]> => (await request("/api/conversations")).json(),
  createConversation: async (document_ids: string[], title: string): Promise<Conversation> =>
    (await request("/api/conversations", json({ document_ids, title }))).json(),
  messages: async (id: string): Promise<Message[]> => (await request(`/api/conversations/${id}/messages`)).json(),
  ask: (id: string, content: string, research: boolean) =>
    request(`/api/conversations/${id}/messages/stream`, json({ content, research })),
  cancel: async (messageId: string) => {
    await request(`/api/messages/${messageId}/cancel`, { method: "POST" });
  },
};

function json(body: unknown): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}
