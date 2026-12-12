import { useEffect, useState } from "react";
import { Lock, Moon, Ban } from "lucide-react";
import * as api from "../api";
import ChatView from "../components/ChatView";
import { useApp } from "../store";

const PERMS: [string, string, string][] = [
  ["open_app", "Launch apps & games", "Start Menu and Desktop shortcuts"],
  ["open_url", "Open websites & ChatGPT", "Browser, Steam, system settings"],
  ["power", "Shutdown, restart, sleep, lock", "Shutdown and restart wait 20 s and can be cancelled"],
  ["input", "Keyboard & mouse", "Type text, press shortcuts, click"],
  ["system", "Volume, media, screenshots, close apps", "Everyday system controls"],
  ["files_read", "Read & open files", "List folders, read or open documents"],
  ["files_write", "Write files anywhere", "Outside the JARVIS workspace"],
  ["shell", "Run shell commands", "PowerShell, 45 s limit, destructive patterns blocked"],
  ["create", "Create in workspace", "Projects, documents, images"],
  ["email", "Read my email", "Check and read messages (read-only)"],
  ["web", "Internet & memory", "Search, fetch pages, remember, tasks"],
];

export default function PcControl() {
  const { settings, saveSettings } = useApp();
  const [target, setTarget] = useState("");
  const [out, setOut] = useState("");
  const [log, setLog] = useState<api.AuditItem[]>([]);
  const refresh = () => api.getAudit().then(setLog).catch(() => {});
  useEffect(() => { refresh(); const t = setInterval(refresh, 4000); return () => clearInterval(t); }, []);
  const run = async (tool: string, args: Record<string, unknown>) => {
    try { setOut((await api.pcAction(tool, args)).result); } catch (e) { setOut(String((e as Error).message)); }
    refresh();
  };
  return (
    <div className="page">
      <header className="page-head"><h2>PC Control</h2><p>Tell JARVIS what to do by voice or text. Every action follows the permissions on the right.</p></header>
      <div className="split">
        <ChatView mode="pc" teamToggle={false} placeholder="e.g. Open Spotify, then turn the volume down" suggestions={["Look at my screen and tell me what is open", "Open Notepad and type a shopping list", "Shut down my laptop", "Close Chrome"]} />
        <div className="side">
          <section className="panel">
            <h4>Quick actions</h4>
            <input className="input" value={target} onChange={(e) => setTarget(e.target.value)} placeholder="App, game, website or path" />
            <div className="row">
              <button className="btn sm" onClick={() => target.trim() && run("open_app", { name: target.trim() })}>App / game</button>
              <button className="btn sm" onClick={() => target.trim() && run("open_url", { url: target.trim() })}>Website</button>
              <button className="btn sm" onClick={() => target.trim() && run("open_path", { path: target.trim() })}>File / folder</button>
            </div>
            <div className="row">
              <button className="btn sm ghost" onClick={() => run("power", { action: "lock" })}><Lock size={14} /> Lock</button>
              <button className="btn sm ghost" onClick={() => run("power", { action: "sleep" })}><Moon size={14} /> Sleep</button>
              <button className="btn sm ghost" onClick={() => run("power", { action: "cancel" })}><Ban size={14} /> Cancel shutdown</button>
            </div>
            {out && <p className="small dim">{out}</p>}
          </section>
          <section className="panel">
            <h4>Permissions</h4>
            <label className="toggle fc"><input type="checkbox" checked={!!settings?.full_control_chat} onChange={(e) => saveSettings({ full_control_chat: e.target.checked })} /> <b>Full control in chat</b></label>
            <p className="small dim">JARVIS does what you ask without asking you to approve each action, and can look at your screen and click, type and press keys itself. Anything set to Deny below stays denied, and destructive commands stay blocked.</p>
            {PERMS.map(([k, t, d]) => (
              <div className="perm" key={k}>
                <span><b>{t}</b><small>{d}</small></span>
                <select value={settings?.permissions[k] || "ask"} onChange={(e) => saveSettings({ permissions: { [k]: e.target.value } })}>
                  <option value="allow">Allow</option><option value="ask">Ask me</option><option value="deny">Deny</option>
                </select>
              </div>
            ))}
          </section>
          <section className="panel">
            <h4>Activity log</h4>
            <div className="log">
              {log.length === 0 && <small className="dim">Nothing yet.</small>}
              {log.map((l, i) => <div key={i}><b>{l.tool}</b> <small>{new Date(l.ts * 1000).toLocaleTimeString()}</small><small className="dim">{l.outcome}</small></div>)}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
