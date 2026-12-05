import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import * as api from "./api";
import { Voice, VState } from "./voice";

export type Page = "home" | "chat" | "models" | "research" | "create" | "pc" | "memory" | "tasks" | "settings" | "learn" | "inbox";
export type Mode = "chat" | "research" | "create" | "pc";
export interface Step { name: string; detail: string; state: "run" | "ok" | "fail" }
export interface Msg { id: string; role: "user" | "assistant"; text: string; steps: Step[]; files: api.FileRef[]; status?: string; error?: boolean }
export interface Approval { id: string; tool: string; args: Record<string, unknown>; category: string }

interface AppCtx {
  ready: boolean; fatal: string;
  page: Page; setPage: (p: Page) => void;
  settings: api.Settings | null; saveSettings: (p: Record<string, unknown>) => Promise<void>;
  models: api.ProviderInfo[]; refreshModels: () => Promise<void>;
  msgs: Record<Mode, Msg[]>; busy: boolean; send: (m: Mode, t: string) => Promise<void>;
  team: boolean; setTeam: (b: boolean) => void;
  approval: Approval | null; answerApproval: (allow: boolean) => void;
  voice: Voice | null; vstate: VState; voiceNote: string;
  feed: api.FeedItem[]; unread: number; toasts: api.FeedItem[]; dismissToast: (id: number) => void;
}

const Ctx = createContext<AppCtx>(null!);
export const useApp = () => useContext(Ctx);

const brief = (a: Record<string, unknown>) => Object.values(a).map((v) => (typeof v === "string" ? v : JSON.stringify(v))).join(", ").slice(0, 70);

export function AppProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [fatal, setFatal] = useState("");
  const [page, setPage] = useState<Page>("home");
  const [settings, setSettings] = useState<api.Settings | null>(null);
  const [models, setModels] = useState<api.ProviderInfo[]>([]);
  const [msgs, setMsgs] = useState<Record<Mode, Msg[]>>({ chat: [], research: [], create: [], pc: [] });
  const [busy, setBusy] = useState(false);
  const [team, setTeam] = useState(false);
  const [approval, setApproval] = useState<Approval | null>(null);
  const [vstate, setVstate] = useState<VState>("off");
  const [voiceNote, setVoiceNote] = useState("");
  const [voice, setVoice] = useState<Voice | null>(null);
  const [feed, setFeed] = useState<api.FeedItem[]>([]);
  const [unread, setUnread] = useState(0);
  const [toasts, setToasts] = useState<api.FeedItem[]>([]);
  const feedAfter = useRef(0);
  const firstFeed = useRef(true);
  const pageRef = useRef(page);
  pageRef.current = page;
  const dismissToast = (id: number) => setToasts((p) => p.filter((x) => x.id !== id));

  const R = useRef({ msgs, busy, team, settings });
  R.current = { msgs, busy, team, settings };

  const refreshModels = useCallback(async () => setModels(await api.getModels()), []);

  useEffect(() => {
    api.initBackend()
      .then(async () => { setSettings(await api.getSettings()); await refreshModels(); setReady(true); })
      .catch((e) => setFatal(String(e.message || e)));
  }, [refreshModels]);

  const send = useCallback(async (mode: Mode, text: string) => {
    if (!text.trim() || R.current.busy) return;
    R.current.busy = true;
    const id = crypto.randomUUID();
    const history = R.current.msgs[mode].filter((m) => m.text && !m.error).slice(-12).map((m) => ({ role: m.role, content: m.text }));
    const patch = (fn: (m: Msg) => Msg) => setMsgs((p) => ({ ...p, [mode]: p[mode].map((m) => (m.id === id ? fn(m) : m)) }));
    setMsgs((p) => ({ ...p, [mode]: [...p[mode], { id: id + "u", role: "user", text, steps: [], files: [] }, { id, role: "assistant", text: "", steps: [], files: [], status: "Thinking…" }] }));
    setBusy(true);
    try {
      await api.streamChat({ message: text, history, mode, team: R.current.team }, (e) => {
        if (e.type === "status") patch((m) => ({ ...m, status: e.text }));
        else if (e.type === "tool") patch((m) => ({ ...m, steps: [...m.steps, { name: e.name, detail: brief(e.args), state: "run" }] }));
        else if (e.type === "tool_result")
          patch((m) => {
            const steps = [...m.steps];
            for (let i = steps.length - 1; i >= 0; i--) if (steps[i].state === "run") { steps[i] = { ...steps[i], state: e.ok ? "ok" : "fail" }; break; }
            return { ...m, steps };
          });
        else if (e.type === "file") patch((m) => ({ ...m, files: [...m.files, { name: e.name, path: e.path, kind: e.kind, size: e.size }] }));
        else if (e.type === "approval") setApproval(e);
        else if (e.type === "final") {
          patch((m) => ({ ...m, text: e.text, status: undefined }));
          if (R.current.settings?.speak) voiceRef.current?.speak(e.text);
        } else if (e.type === "error") patch((m) => ({ ...m, text: e.text, error: true, status: undefined }));
      });
    } catch (err) {
      patch((m) => ({ ...m, text: String((err as Error).message || err), error: true, status: undefined }));
    } finally {
      R.current.busy = false;
      setBusy(false);
      setApproval(null);
    }
  }, []);

  // voice
  const voiceRef = useRef<Voice | null>(null);
  const sendRef = useRef(send);
  sendRef.current = send;
  useEffect(() => {
    if (!ready) return;
    const v = new Voice((t) => { setPage("chat"); sendRef.current("chat", t); }, setVstate, setVoiceNote);
    voiceRef.current = v;
    setVoice(v);
    return () => v.setWake(false);
  }, [ready]);
  useEffect(() => { voice?.setWake(!!settings?.wake_word); }, [voice, settings?.wake_word]);

  useEffect(() => {
    if (!ready) return;
    const t = setInterval(async () => {
      try {
        const r = await api.getFeed(feedAfter.current);
        if (r.items.length) {
          feedAfter.current = r.last;
          setFeed((p) => [...r.items.slice().reverse(), ...p].slice(0, 200));
          if (!firstFeed.current) {
            if (pageRef.current !== "inbox") setUnread((u) => u + r.items.length);
            setToasts((p) => [...p, ...r.items].slice(-3));
            r.items.forEach((it) => setTimeout(() => setToasts((p) => p.filter((x) => x.id !== it.id)), 7000));
          }
        }
      } catch { /* backend busy */ }
      firstFeed.current = false;
    }, 3000);
    return () => clearInterval(t);
  }, [ready]);
  useEffect(() => { if (page === "inbox") setUnread(0); }, [page]);

  const saveSettings = async (p: Record<string, unknown>) => setSettings(await api.putSettings(p));
  const answerApproval = (allow: boolean) => { if (approval) api.approve(approval.id, allow); setApproval(null); };

  return (
    <Ctx.Provider value={{ ready, fatal, page, setPage, settings, saveSettings, models, refreshModels, msgs, busy, send, team, setTeam, approval, answerApproval, voice, vstate, voiceNote, feed, unread, toasts, dismissToast }}>
      {children}
    </Ctx.Provider>
  );
}
