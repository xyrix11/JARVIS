import { useState } from "react";
import * as api from "../api";
import { useApp } from "../store";

const HINT: Record<string, string> = { openai: "platform.openai.com/api-keys", anthropic: "console.anthropic.com/settings/keys", google: "aistudio.google.com/apikey",
  groq: "console.groq.com/keys", openrouter: "openrouter.ai/keys", mistral: "console.mistral.ai/api-keys" };

export default function Models() {
  const { models, refreshModels, settings, saveSettings } = useApp();
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");

  const connect = async (id: string) => {
    if (!keys[id]) return;
    setBusy(id); setMsg({ ...msg, [id]: "Testing key…" });
    try {
      const r = await api.setKey(id, keys[id]);
      setMsg({ ...msg, [id]: r.ok ? "Connected." : `Key rejected: ${r.error}` });
      if (r.ok) setKeys({ ...keys, [id]: "" });
    } catch (e) { setMsg({ ...msg, [id]: String(e) }); }
    setBusy(""); await refreshModels();
  };

  return (
    <div className="page scroll">
      <header className="page-head"><h2>AI Models</h2><p>Keys are stored in your operating system's credential vault (Windows Credential Manager), never in files. The JARVIS Brain leads; with two or more models connected, Team mode lets them draft, review and merge together.</p></header>
      <div className="grid">
        {models.map((m) => (
          <section className="panel model-card" key={m.id}>
            <div className="row between"><h3><span className={`logo ${m.id}`}>{m.name[0]}</span> {m.name}</h3><small className={m.connected ? "ok" : "off"}>● {m.connected ? "Connected" : "Not connected"}</small></div>
            {m.connected && <p className="small dim">Key {m.masked}</p>}
            <input className="input" type="password" autoComplete="off" placeholder={m.connected ? "Replace API key" : `Paste API key (${HINT[m.id]})`} value={keys[m.id] || ""} onChange={(e) => setKeys({ ...keys, [m.id]: e.target.value })} />
            <label className="small dim">Model</label>
            <input className="input" defaultValue={m.model} onBlur={(e) => e.target.value !== m.model && saveSettings({ models: { [m.id]: e.target.value.trim() } }).then(refreshModels)} />
            <div className="row">
              <button className="btn" disabled={busy === m.id || !keys[m.id]} onClick={() => connect(m.id)}>{m.connected ? "Replace key" : "Connect"}</button>
              {m.connected && <button className="btn ghost" onClick={async () => { await api.delKey(m.id); await refreshModels(); }}>Disconnect</button>}
              {m.connected && <button className={`btn ${settings?.primary === m.id ? "" : "ghost"}`} onClick={() => saveSettings({ primary: m.id })}>{settings?.primary === m.id ? "Brain ✓" : "Use as brain"}</button>}
            </div>
            {msg[m.id] && <p className="small">{msg[m.id]}</p>}
          </section>
        ))}
      </div>
    </div>
  );
}
