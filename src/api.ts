import { invoke } from "@tauri-apps/api/core";

export type Perm = "allow" | "ask" | "deny";
export interface Settings {
  user_title: string; humour: number; primary: string;
  models: Record<string, string>; permissions: Record<string, Perm>;
  wake_word: boolean; speak: boolean; workspace: string; core_notes: string; full_control_chat: boolean;
  notify: { enabled: boolean; announce: boolean; forward: boolean; emails: boolean; filter: string };
}
export interface ProviderInfo { id: string; name: string; connected: boolean; masked: string; model: string }
export interface MemoryItem { id: number; text: string; created: number }
export interface TaskItem { id: number; text: string; done: number }
export interface AuditItem { ts: number; tool: string; args: string; outcome: string }
export type ChatEvent =
  | { type: "status"; text: string }
  | { type: "tool"; name: string; args: Record<string, unknown> }
  | { type: "tool_result"; name: string; ok: boolean }
  | { type: "file"; name: string; path: string; kind: FileRef["kind"]; size: number }
  | { type: "approval"; id: string; tool: string; args: Record<string, unknown>; category: string }
  | { type: "final"; text: string }
  | { type: "error"; text: string };

let base = "http://127.0.0.1:8765";
let token = "dev-token";

export async function initBackend(): Promise<void> {
  try {
    const i = await invoke<{ port: number; token: string }>("backend_info");
    base = `http://127.0.0.1:${i.port}`;
    token = i.token;
  } catch { /* plain browser (npm run dev): use dev defaults */ }
  for (let n = 0; n < 80; n++) {
    try { if ((await fetch(`${base}/health`)).ok) return; } catch { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error("The JARVIS backend did not start. Check that Python and the requirements are installed.");
}

const headers = () => ({ "Content-Type": "application/json", Authorization: `Bearer ${token}` });

async function req<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const r = await fetch(base + path, { method, headers: headers(), body: body === undefined ? undefined : JSON.stringify(body) });
  if (!r.ok) {
    const t = await r.text();
    let msg = t || r.statusText;
    try { const d = JSON.parse(t).detail; if (typeof d === "string") msg = d; } catch { /* plain text */ }
    throw new Error(msg);
  }
  return r.json();
}

export const getSettings = () => req<Settings>("/settings");
export const putSettings = (p: Partial<Settings> | Record<string, unknown>) => req<Settings>("/settings", "PUT", p);
export const getModels = () => req<ProviderInfo[]>("/models");
export const setKey = (provider: string, key: string) => req<{ ok: boolean; error: string }>("/keys", "POST", { provider, key });
export const delKey = (provider: string) => req<unknown>(`/keys/${provider}`, "DELETE");
export const approve = (id: string, allow: boolean) => req<unknown>("/approve", "POST", { id, allow });
export const getSystem = () => req<{ cpu: number; mem_used: number; mem_total: number }>("/system");
export const getAudit = () => req<AuditItem[]>("/audit");
export const pcAction = (tool: string, args: Record<string, unknown>) => req<{ result: string }>("/pc/action", "POST", { tool, args });
export const openExternal = (url: string) => pcAction("open_url", { url });

export interface FileRef { name: string; path: string; kind: "image" | "video" | "audio" | "html" | "doc" | "code" | "other"; size: number }
export const email = {
  get: () => req<{ user: string; host: string; has_password: boolean }>("/email/config"),
  save: (b: { user: string; host: string; password: string }) => req<{ user: string; host: string; has_password: boolean }>("/email/config", "PUT", b),
  test: () => req<{ result: string }>("/email/test", "POST"),
};
export async function fileBlobUrl(path: string): Promise<string> {
  const r = await fetch(`${base}/file?path=${encodeURIComponent(path)}`, { headers: { Authorization: `Bearer ${token}` } });
  if (!r.ok) throw new Error("no preview");
  return URL.createObjectURL(await r.blob());
}
export const fileText = (path: string) => req<{ text: string }>(`/file/text?path=${encodeURIComponent(path)}`);

export interface FeedItem { id: number; ts: number; kind: "notification" | "email"; app: string; title: string; body: string }
export const getFeed = (after: number) => req<{ items: FeedItem[]; last: number; error: string }>(`/feed?after=${after}`);
export interface TgInfo { cfg: { owner_phone: string; chat_id: number; name: string; autostart: boolean; full_control: boolean }; has_token: boolean; status: { running: boolean; error: string; bot: string; paired: boolean; name: string } }
export const telegram = {
  get: () => req<TgInfo>("/telegram/config"),
  save: (b: { owner_phone: string; autostart: boolean; full_control: boolean; token: string }) => req<TgInfo>("/telegram/config", "PUT", b),
  start: () => req<TgInfo["status"]>("/telegram/start", "POST"),
  stop: () => req<TgInfo["status"]>("/telegram/stop", "POST"),
  test: () => req<{ ok: boolean }>("/telegram/test", "POST"),
  unpair: () => req<TgInfo["status"]>("/telegram/unpair"),
};
export interface SceneObj { id: string; shape: string; size: number | number[]; color: string; position: number[]; label?: string; glow?: boolean; opacity?: number; spin?: number; orbit?: { around: string; radius: number; speed: number } }
export interface Lesson { id: number; title: string; summary: string; steps: { heading: string; text: string }[]; scene: { objects: SceneObj[]; links: string[][] }; quiz: { q: string; options: string[]; answer: number }[] }
export const lessons = {
  make: (topic: string, level: string) => req<Lesson>("/learn", "POST", { topic, level }),
  list: () => req<{ id: number; topic: string }[]>("/lessons"),
  get: (id: number) => req<Lesson>(`/lessons/${id}`),
};
export interface VoiceEvent { id: number; type: string; text?: string }
export const voice = {
  start: () => req<unknown>("/voice/start", "POST"),
  stop: () => req<unknown>("/voice/stop", "POST"),
  ptt: () => req<unknown>("/voice/ptt", "POST"),
  speak: (text: string) => req<unknown>("/voice/speak", "POST", { text }),
  stopSpeaking: () => req<unknown>("/voice/stop_speaking", "POST"),
  poll: (after: number) => req<{ state: string; error: string; events: VoiceEvent[] }>(`/voice/poll?after=${after}`),
};
export const selfCheck = () => req<{ name: string; ok: boolean; hint: string }[]>("/selfcheck");

export const memory = {
  list: () => req<MemoryItem[]>("/memory"),
  add: (text: string) => req<unknown>("/memory", "POST", { text }),
  del: (id: number) => req<unknown>(`/memory/${id}`, "DELETE"),
};
export const tasks = {
  list: () => req<TaskItem[]>("/tasks"),
  add: (text: string) => req<unknown>("/tasks", "POST", { text }),
  toggle: (id: number, done: boolean) => req<unknown>(`/tasks/${id}`, "PATCH", { done }),
  del: (id: number) => req<unknown>(`/tasks/${id}`, "DELETE"),
};

export async function streamChat(
  body: { message: string; history: { role: string; content: string }[]; mode: string; team: boolean },
  onEvent: (e: ChatEvent) => void,
) {
  const r = await fetch(base + "/chat", { method: "POST", headers: headers(), body: JSON.stringify(body) });
  if (!r.ok || !r.body) throw new Error(`Backend error ${r.status}`);
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i: number;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (line) onEvent(JSON.parse(line));
    }
  }
}
