import { useEffect, useState } from "react";
import * as api from "../api";
import { useApp } from "../store";

const HUMOUR = ["Strictly business", "Dry", "Witty", "Sardonic"];

export default function Settings() {
  const { settings, saveSettings, setPage, voice, voiceNote } = useApp();
  const [em, setEm] = useState({ user: "", host: "imap.gmail.com", password: "" });
  const [hasPw, setHasPw] = useState(false);
  const [note, setNote] = useState("");
  useEffect(() => { api.email.get().then((e) => { setEm({ user: e.user, host: e.host, password: "" }); setHasPw(e.has_password); }).catch(() => {}); }, []);
  if (!settings) return null;
  const saveEmail = async () => { try { const r = await api.email.save(em); setHasPw(r.has_password); setEm({ ...em, password: "" }); setNote("Email settings saved."); } catch (e) { setNote(String((e as Error).message)); } };
  const testEmail = async () => { setNote("Checking…"); try { setNote((await api.email.test()).result); } catch (e) { setNote("Problem: " + (e as Error).message); } };
  return (
    <div className="page scroll narrow">
      <header className="page-head"><h2>Settings</h2><p>Personality, voice, and email.</p></header>
      <section className="panel form">
        <h4>Personality</h4>
        <label>What should JARVIS call you?<input className="input" defaultValue={settings.user_title} onBlur={(e) => saveSettings({ user_title: e.target.value.trim() || "Sir" })} /></label>
        <label>Style: <b>{HUMOUR[settings.humour]}</b><input type="range" min={0} max={3} value={settings.humour} onChange={(e) => saveSettings({ humour: +e.target.value })} /></label>
        <label>Workspace folder (where files and images are saved)<input className="input" defaultValue={settings.workspace} onBlur={(e) => saveSettings({ workspace: e.target.value.trim() })} /></label>
      </section>
      <section className="panel form">
        <h4>Voice</h4>
        <label className="toggle"><input type="checkbox" checked={settings.wake_word} disabled={!voice?.supported} onChange={(e) => saveSettings({ wake_word: e.target.checked })} /> Listen for “Hey JARVIS”</label>
        <label className="toggle"><input type="checkbox" checked={settings.speak} onChange={(e) => saveSettings({ speak: e.target.checked })} /> Speak replies aloud</label>
        {voiceNote && <p className="small dim">{voiceNote}</p>}
      </section>
      <section className="panel form">
        <h4>Email (read-only)</h4>
        <p className="small dim">For Gmail, turn on 2-Step Verification and create an App Password at myaccount.google.com/apppasswords. JARVIS can read email but never sends, deletes or marks anything read.</p>
        <label>Email address<input className="input" value={em.user} onChange={(e) => setEm({ ...em, user: e.target.value })} placeholder="you@gmail.com" /></label>
        <label>App password {hasPw && <span className="ok small">saved</span>}<input className="input" type="password" value={em.password} onChange={(e) => setEm({ ...em, password: e.target.value })} placeholder={hasPw ? "Leave empty to keep" : "16-letter app password"} /></label>
        <div className="row"><button className="btn" onClick={saveEmail}>Save</button><button className="btn ghost" onClick={testEmail}>Test email</button></div>
        {note && <p className="small" style={{ whiteSpace: "pre-wrap" }}>{note}</p>}
      </section>
      <section className="panel form">
        <div className="row between"><span>API keys and the model that leads the JARVIS Brain</span><button className="btn" onClick={() => setPage("models")}>AI Models</button></div>
        <div className="row between"><span>What JARVIS may do on this PC</span><button className="btn" onClick={() => setPage("pc")}>Permissions</button></div>
      </section>
    </div>
  );
}
