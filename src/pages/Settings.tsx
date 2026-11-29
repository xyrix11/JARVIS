import { useEffect, useState } from "react";
import * as api from "../api";
import { useApp } from "../store";

const HUMOUR = ["Strictly business", "Dry", "Witty", "Sardonic"];

export default function Settings() {
  const { settings, saveSettings, setPage, voice, voiceNote, vstate } = useApp();
  const [em, setEm] = useState({ user: "", host: "imap.gmail.com", password: "" });
  const [hasPw, setHasPw] = useState(false);
  const [emNote, setEmNote] = useState("");
  const [wa, setWa] = useState<api.WaCfg & { twilio_token: string }>({ twilio_sid: "", sandbox_number: "+14155238886", owner_number: "", autostart: false, twilio_token: "" });
  const [wInfo, setWInfo] = useState<api.WaInfo | null>(null);
  const [waNote, setWaNote] = useState("");
  const [checks, setChecks] = useState<{ name: string; ok: boolean; hint: string }[] | null>(null);

  const loadWa = () => api.whatsapp.get().then((i) => { setWInfo(i); setWa((p) => ({ ...p, ...i.cfg })); }).catch(() => {});
  useEffect(() => {
    api.email.get().then((e) => { setEm({ user: e.user, host: e.host, password: "" }); setHasPw(e.has_password); }).catch(() => {});
    loadWa();
  }, []);
  if (!settings) return null;

  const saveEmail = async () => { try { const r = await api.email.save(em); setHasPw(r.has_password); setEm({ ...em, password: "" }); setEmNote("Saved."); } catch (e) { setEmNote((e as Error).message); } };
  const testEmail = async () => { setEmNote("Checking…"); try { setEmNote((await api.email.test()).result); } catch (e) { setEmNote("Problem: " + (e as Error).message); } };
  const waAct = async (label: string, fn: () => Promise<unknown>) => { setWaNote(label + "…"); try { await fn(); setWaNote("Done."); } catch (e) { setWaNote("Problem: " + (e as Error).message); } loadWa(); };
  const setW = (k: keyof typeof wa) => (e: React.ChangeEvent<HTMLInputElement>) => setWa({ ...wa, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  return (
    <div className="page scroll narrow">
      <header className="page-head"><h2>Settings</h2></header>

      <section className="panel form">
        <h4>Voice</h4>
        <label className="toggle"><input type="checkbox" checked={settings.wake_word} onChange={(e) => saveSettings({ wake_word: e.target.checked })} /> Listen for “Hey JARVIS”</label>
        <label className="toggle"><input type="checkbox" checked={settings.speak} onChange={(e) => saveSettings({ speak: e.target.checked })} /> Speak replies aloud</label>
        <div className="row">
          <button className="btn ghost sm" onClick={() => voice?.pushToTalk()}>Test microphone</button>
          <button className="btn ghost sm" onClick={() => voice?.speak("Systems online. Voice test successful.")}>Test voice</button>
          <button className="btn ghost sm" onClick={() => voice?.stopSpeaking()}>Stop speaking</button>
        </div>
        <p className="small dim">Voice state: <b>{vstate}</b>. {voiceNote || "Uses Windows' built-in speech engine, so it works offline. Connect Groq in AI Models for even better accuracy."}</p>
      </section>

      <section className="panel form">
        <h4>WhatsApp from your phone</h4>
        <p className="small dim">Chat with JARVIS on WhatsApp (including voice notes, photos and videos to edit). It uses Twilio's free WhatsApp sandbox: in Twilio Console open Messaging → Try it out → Send a WhatsApp message, then send the “join …” text it shows from your phone. You must rejoin every 3 days, and the free trial allows about 50 messages a day. JARVIS replies with text only, and only obeys your number.</p>
        <label>Twilio Account SID<input className="input" value={wa.twilio_sid} onChange={setW("twilio_sid")} placeholder="ACxxxxxxxx…" /></label>
        <label>Auth Token {wInfo?.has_token && <span className="ok small">saved</span>}<input className="input" type="password" value={wa.twilio_token} onChange={setW("twilio_token")} placeholder={wInfo?.has_token ? "Leave empty to keep" : "Paste token"} /></label>
        <label>Sandbox number (shown in Twilio)<input className="input" value={wa.sandbox_number} onChange={setW("sandbox_number")} /></label>
        <label>Your WhatsApp number<input className="input" value={wa.owner_number} onChange={setW("owner_number")} placeholder="+919876543210" /></label>
        <label className="toggle"><input type="checkbox" checked={wa.autostart} onChange={setW("autostart")} /> Start automatically when JARVIS opens</label>
        <div className="row">
          <button className="btn" onClick={() => waAct("Saving", async () => { await api.whatsapp.save(wa); setWa((p) => ({ ...p, twilio_token: "" })); })}>Save</button>
          {wInfo?.status.running
            ? <button className="btn ghost" onClick={() => waAct("Stopping", api.whatsapp.stop)}>Stop</button>
            : <button className="btn" onClick={() => waAct("Starting", api.whatsapp.start)}>Start</button>}
          <span className={wInfo?.status.running ? "ok small" : "off small"}>{wInfo?.status.running ? "● Online" : "● Off"}</span>
        </div>
        {(waNote || wInfo?.status.error) && <p className="small" style={{ color: wInfo?.status.error ? "#ffb3bb" : undefined }}>{wInfo?.status.error || waNote}</p>}
      </section>

      <section className="panel form">
        <h4>Email (read-only)</h4>
        <p className="small dim">For Gmail: turn on 2-Step Verification, then create an App Password at myaccount.google.com/apppasswords. JARVIS can read mail but never sends, deletes or marks anything read.</p>
        <label>Email address<input className="input" value={em.user} onChange={(e) => setEm({ ...em, user: e.target.value })} placeholder="you@gmail.com" /></label>
        <label>App password {hasPw && <span className="ok small">saved</span>}<input className="input" type="password" value={em.password} onChange={(e) => setEm({ ...em, password: e.target.value })} placeholder={hasPw ? "Leave empty to keep" : "16-letter app password"} /></label>
        <div className="row"><button className="btn" onClick={saveEmail}>Save</button><button className="btn ghost" onClick={testEmail}>Test email</button></div>
        {emNote && <p className="small" style={{ whiteSpace: "pre-wrap" }}>{emNote}</p>}
      </section>

      <section className="panel form">
        <h4>Personality</h4>
        <label>What should JARVIS call you?<input className="input" defaultValue={settings.user_title} onBlur={(e) => saveSettings({ user_title: e.target.value.trim() || "Sir" })} /></label>
        <label>Style: <b>{HUMOUR[settings.humour]}</b><input type="range" min={0} max={3} value={settings.humour} onChange={(e) => saveSettings({ humour: +e.target.value })} /></label>
        <label>Workspace folder (where files, images and videos are saved)<input className="input" defaultValue={settings.workspace} onBlur={(e) => saveSettings({ workspace: e.target.value.trim() })} /></label>
      </section>

      <section className="panel form">
        <h4>Self-check</h4>
        <p className="small dim">Finds problems for you and says how to fix each one.</p>
        <div className="row"><button className="btn" onClick={async () => { setChecks(null); try { setChecks(await api.selfCheck()); } catch (e) { setChecks([{ name: "Backend", ok: false, hint: (e as Error).message }]); } }}>Run self-check</button>
          <button className="btn ghost" onClick={() => setPage("pc")}>Permissions</button><button className="btn ghost" onClick={() => setPage("models")}>AI Models</button></div>
        {checks && <div className="list">{checks.map((c) => (
          <div className="item" key={c.name}><span><b className={c.ok ? "ok" : "bad"}>{c.ok ? "✓" : "✗"}</b> {c.name}{!c.ok && c.hint && <small className="dim" style={{ display: "block" }}>{c.hint}</small>}</span></div>
        ))}</div>}
      </section>
    </div>
  );
}
