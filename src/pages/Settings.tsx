import { useEffect, useState } from "react";
import * as api from "../api";
import { useApp } from "../store";

const HUMOUR = ["Strictly business", "Dry", "Witty", "Sardonic"];
type Tab = "voice" | "phone" | "notify" | "style" | "health";
const TABS: [Tab, string][] = [["voice", "Voice"], ["phone", "Phone"], ["notify", "Notifications & Email"], ["style", "Personality"], ["health", "Health check"]];

export default function Settings() {
  const { settings, saveSettings, setPage, voice, voiceNote, vstate } = useApp();
  const [tab, setTab] = useState<Tab>("voice");
  const [tg, setTg] = useState({ owner_phone: "", autostart: true, full_control: false, token: "" });
  const [tgInfo, setTgInfo] = useState<api.TgInfo | null>(null);
  const [tgNote, setTgNote] = useState("");
  const [em, setEm] = useState({ user: "", host: "imap.gmail.com", password: "" });
  const [hasPw, setHasPw] = useState(false);
  const [emNote, setEmNote] = useState("");
  const [checks, setChecks] = useState<{ name: string; ok: boolean; hint: string }[] | null>(null);

  // Only the first load fills the form; later refreshes update the status line only, so typing is never overwritten.
  const loadTg = (first = false) => api.telegram.get().then((i) => { setTgInfo(i); if (first) setTg((p) => ({ ...p, owner_phone: i.cfg.owner_phone, autostart: i.cfg.autostart, full_control: i.cfg.full_control })); }).catch(() => {});
  useEffect(() => {
    loadTg(true);
    api.email.get().then((e) => { setEm({ user: e.user, host: e.host, password: "" }); setHasPw(e.has_password); }).catch(() => {});
    const t = setInterval(() => loadTg(false), 4000);
    return () => clearInterval(t);
  }, []);
  if (!settings) return null;
  const n = settings.notify;
  const setN = (patch: Partial<typeof n>) => saveSettings({ notify: patch });

  const tgAct = async (label: string, fn: () => Promise<unknown>) => { setTgNote(label + "…"); try { await fn(); setTgNote("Done."); } catch (e) { setTgNote("Problem: " + (e as Error).message); } loadTg(); };
  const st = tgInfo?.status;
  const saveEmail = async () => { try { const r = await api.email.save(em); setHasPw(r.has_password); setEm({ ...em, password: "" }); setEmNote("Saved."); } catch (e) { setEmNote((e as Error).message); } };
  const testEmail = async () => { setEmNote("Checking…"); try { setEmNote((await api.email.test()).result); } catch (e) { setEmNote("Problem: " + (e as Error).message); } };

  return (
    <div className="page scroll narrow">
      <header className="page-head"><h2>Settings</h2></header>
      <div className="tabs">{TABS.map(([id, label]) => <button key={id} className={`tab ${tab === id ? "active" : ""}`} onClick={() => setTab(id)}>{label}</button>)}</div>

      {tab === "voice" && (
        <section className="panel form">
          <label className="toggle"><input type="checkbox" checked={settings.wake_word} onChange={(e) => saveSettings({ wake_word: e.target.checked })} /> Listen for “Hey JARVIS”</label>
          <label className="toggle"><input type="checkbox" checked={settings.speak} onChange={(e) => saveSettings({ speak: e.target.checked })} /> Speak replies aloud</label>
          <div className="row">
            <button className="btn ghost sm" onClick={() => voice?.pushToTalk()}>Test microphone</button>
            <button className="btn ghost sm" onClick={() => voice?.speak("Systems online. Voice test successful.")}>Test voice</button>
            <button className="btn ghost sm" onClick={() => voice?.stopSpeaking()}>Stop speaking</button>
          </div>
          <p className="small dim">State: <b>{vstate}</b>. {voiceNote || "Uses Windows' own speech engine, so it works offline. Connect Groq in AI Models for more accurate commands and voice notes."}</p>
        </section>
      )}

      {tab === "phone" && (
        <section className="panel form">
          <h4>Control JARVIS from your phone (Telegram)</h4>
          <p className="small dim">Free, official, no Twilio. Messages, voice notes, photos and videos work, and JARVIS can send files and screenshots back.</p>
          <ol className="small dim steps-list">
            <li>In Telegram, search for <b>@BotFather</b>, send <code>/newbot</code>, follow the questions, and copy the token it gives you.</li>
            <li>Type your phone number and paste the token below, then press <b>Save</b> and <b>Start</b>.</li>
            <li>Open your new bot in Telegram, press Start, and tap <b>Share my number</b>. JARVIS pairs only if it matches your number.</li>
          </ol>
          <label>Your phone number<input className="input" value={tg.owner_phone} onChange={(e) => setTg({ ...tg, owner_phone: e.target.value })} placeholder="+919876543210" /></label>
          <label>Bot token {tgInfo?.has_token && <span className="ok small">saved</span>}<input className="input" type="password" value={tg.token} onChange={(e) => setTg({ ...tg, token: e.target.value })} placeholder={tgInfo?.has_token ? "Leave empty to keep" : "123456:ABC…"} /></label>
          <label className="toggle"><input type="checkbox" checked={tg.autostart} onChange={(e) => setTg({ ...tg, autostart: e.target.checked })} /> Connect automatically when JARVIS opens</label>
          <label className="toggle"><input type="checkbox" checked={tg.full_control} onChange={(e) => setTg({ ...tg, full_control: e.target.checked })} /> Full control from my phone</label>
          <p className="small dim">Turns on /remote (tap-to-click remote desktop) and lets tasks from your phone run without asking you to approve each one (keyboard, files, shell, power). Anyone who gets into your Telegram account could then control this laptop, so use a Telegram passcode lock. Destructive commands stay blocked, and anything you set to Deny in Permissions stays denied. Save to apply.</p>
          <div className="row">
            <button className="btn" onClick={() => tgAct("Saving", async () => { await api.telegram.save(tg); setTg((p) => ({ ...p, token: "" })); })}>Save</button>
            {st?.running ? <button className="btn ghost" onClick={() => tgAct("Stopping", api.telegram.stop)}>Stop</button> : <button className="btn" onClick={() => tgAct("Starting", api.telegram.start)}>Start</button>}
            <button className="btn ghost" disabled={!st?.paired} onClick={() => tgAct("Sending", api.telegram.test)}>Send test</button>
            {st?.paired && <button className="btn ghost" onClick={() => tgAct("Unpairing", api.telegram.unpair)}>Unpair</button>}
          </div>
          <p className="small">
            <span className={st?.running ? "ok" : "off"}>● {st?.running ? "Online" : "Off"}</span>{" "}
            {st?.running && (st.paired ? <span className="ok">· Paired with {st.name || "you"}</span> : <span className="dim">· Waiting: open <a href="#" onClick={(e) => { e.preventDefault(); api.openExternal(`https://t.me/${st.bot}`); }}>@{st.bot}</a> and tap Share my number</span>)}
          </p>
          {(tgNote || st?.error) && <p className="small" style={{ color: st?.error ? "#ffb3bb" : undefined }}>{st?.error || tgNote}</p>}
          <p className="small dim">Telegram bot chats are encrypted in transit but not end-to-end, so don't send passwords. Risky actions ask you to tap Allow on your phone.</p>
        </section>
      )}

      {tab === "notify" && (
        <>
          <section className="panel form">
            <h4>Notifications and social media</h4>
            <p className="small dim">JARVIS never logs into your accounts. It reads the notification banners Windows already shows, from Instagram, Facebook, WhatsApp, X, Gmail and more. For websites, allow notifications for the site in Chrome or Edge, or use the app.</p>
            <label className="toggle"><input type="checkbox" checked={n.enabled} onChange={(e) => setN({ enabled: e.target.checked })} /> Read my Windows notifications (shows in Inbox)</label>
            <label className="toggle"><input type="checkbox" checked={n.announce} onChange={(e) => setN({ announce: e.target.checked, enabled: e.target.checked || n.enabled })} /> Say new notifications aloud</label>
            <label className="toggle"><input type="checkbox" checked={n.forward} onChange={(e) => setN({ forward: e.target.checked, enabled: e.target.checked || n.enabled })} /> Send them to my phone (Telegram)</label>
            <label>Only these apps or words (comma separated, empty means all)<input className="input" defaultValue={n.filter} onBlur={(e) => setN({ filter: e.target.value })} placeholder="instagram, whatsapp, bank" /></label>
          </section>
          <section className="panel form">
            <h4>Email (read-only)</h4>
            <p className="small dim">For Gmail, turn on 2-Step Verification and make an App Password at myaccount.google.com/apppasswords. JARVIS only reads; it never sends, deletes or marks mail as read.</p>
            <label>Email address<input className="input" value={em.user} onChange={(e) => setEm({ ...em, user: e.target.value })} placeholder="you@gmail.com" /></label>
            <label>App password {hasPw && <span className="ok small">saved</span>}<input className="input" type="password" value={em.password} onChange={(e) => setEm({ ...em, password: e.target.value })} placeholder={hasPw ? "Leave empty to keep" : "16-letter app password"} /></label>
            <label className="toggle"><input type="checkbox" checked={n.emails} onChange={(e) => setN({ emails: e.target.checked })} /> Announce new emails (checked every 2 minutes)</label>
            <div className="row"><button className="btn" onClick={saveEmail}>Save</button><button className="btn ghost" onClick={testEmail}>Test email</button></div>
            {emNote && <p className="small" style={{ whiteSpace: "pre-wrap" }}>{emNote}</p>}
            <p className="small dim">Say “read my emails” or “any new notifications?” any time.</p>
          </section>
        </>
      )}

      {tab === "style" && (
        <section className="panel form">
          <label>What should JARVIS call you?<input className="input" defaultValue={settings.user_title} onBlur={(e) => saveSettings({ user_title: e.target.value.trim() || "Sir" })} /></label>
          <label>Style: <b>{HUMOUR[settings.humour]}</b><input type="range" min={0} max={3} value={settings.humour} onChange={(e) => saveSettings({ humour: +e.target.value })} /></label>
          <label>Workspace folder (where files, images and videos are saved)<input className="input" defaultValue={settings.workspace} onBlur={(e) => saveSettings({ workspace: e.target.value.trim() })} /></label>
          <div className="row"><button className="btn ghost" onClick={() => setPage("memory")}>Core notes</button><button className="btn ghost" onClick={() => setPage("pc")}>Permissions</button><button className="btn ghost" onClick={() => setPage("models")}>AI Models</button></div>
        </section>
      )}

      {tab === "health" && (
        <section className="panel form">
          <p className="small dim">Finds problems for you and says how to fix each one.</p>
          <div className="row"><button className="btn" onClick={async () => { setChecks(null); try { setChecks(await api.selfCheck()); } catch (e) { setChecks([{ name: "Backend", ok: false, hint: (e as Error).message }]); } }}>Run self-check</button></div>
          {checks && <div className="list">{checks.map((c) => (
            <div className="item" key={c.name}><span><b className={c.ok ? "ok" : "bad"}>{c.ok ? "✓" : "✗"}</b> {c.name}{!c.ok && c.hint && <small className="dim" style={{ display: "block" }}>{c.hint}</small>}</span></div>
          ))}</div>}
        </section>
      )}
    </div>
  );
}
