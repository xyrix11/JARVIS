import { useEffect, useState } from "react";
import * as api from "../api";
import ChatView from "../components/ChatView";
import { useApp } from "../store";

const PERMS: [string, string, string][] = [
  ["open_app", "Launch apps & games", "Start Menu and Desktop shortcuts"],
  ["open_url", "Open websites & links", "Browser, Steam, system settings"],
  ["files_read", "Read & open files", "List folders, read or open documents"],
  ["files_write", "Write files anywhere", "Outside the JARVIS workspace"],
  ["shell", "Run shell commands", "PowerShell, 45 s limit, destructive patterns blocked"],
  ["create", "Create in workspace", "Projects, documents, images"],
  ["email", "Read my email", "Check and read messages (read-only)"],
  ["phone", "Phone me", "Place calls to your mobile"],
  ["web", "Internet & memory", "Search, fetch pages, remember, tasks"],
];

export default function PcControl() {
  const { settings, saveSettings } = useApp();
  const [target, setTarget] = useState("");
  const [out, setOut] = useState("");
  const [log, setLog] = useState<api.AuditItem[]>([]);
  const refresh = () => api.getAudit().then(setLog).catch(() => {});
  useEffect(() => { refresh(); const t = setInterval(refresh, 4000); return () => clearInterval(t); }, []);
  const run = async (tool: string, key: string) => {
    if (!target.trim()) return;
    try { setOut((await api.pcAction(tool, { [key]: target.trim() })).result); } catch (e) { setOut(String(e)); }
    refresh();
  };
  return (
    <div className="page">
      <h2>PC Control</h2>
      <p className="dim">Tell JARVIS what to do by voice or text. Every action follows the permissions on the right.</p>
      <div className="split">
        <ChatView mode="pc" teamToggle={false} placeholder="e.g. Open Spotify and Steam" suggestions={["Open Notepad", "How much memory and disk space do I have free?", "Open my Downloads folder"]} />
        <div className="side">
          <section className="panel">
            <h4>Quick launch</h4>
            <input className="input" value={target} onChange={(e) => setTarget(e.target.value)} placeholder="App, game, website or path" />
            <div className="row">
              <button className="btn sm" onClick={() => run("open_app", "name")}>App / game</button>
              <button className="btn sm" onClick={() => run("open_url", "url")}>Website</button>
              <button className="btn sm" onClick={() => run("open_path", "path")}>File / folder</button>
            </div>
            {out && <p className="small dim">{out}</p>}
          </section>
          <section className="panel">
            <h4>Permissions</h4>
            {PERMS.map(([k, t, d]) => (
              <div className="perm" key={k}>
                <span><b>{t}</b><small>{d}</small></span>
                <select value={settings?.permissions[k]} onChange={(e) => saveSettings({ permissions: { [k]: e.target.value } })}>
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
