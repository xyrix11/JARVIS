import { useEffect, useState } from "react";
import * as api from "../api";

type Form = api.PhoneCfg & { twilio_token: string; phone_pin: string; email_pw: string };
const blank: Form = { twilio_sid: "", twilio_number: "", owner_number: "", email_user: "", email_host: "imap.gmail.com", voice: "Polly.Brian-Neural", language: "en-IN",
  watch_email: false, autostart: false, twilio_token: "", phone_pin: "", email_pw: "" };

export default function PhonePage() {
  const [f, setF] = useState<Form>(blank);
  const [info, setInfo] = useState<api.PhoneInfo | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = () => api.phone.get().then((i) => { setInfo(i); setF((p) => ({ ...p, ...i.cfg })); }).catch((e) => setNote(String(e.message)));
  useEffect(() => { load(); }, []);

  const run = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(true); setNote(label + "…");
    try { const r = (await fn()) as { result?: string } | undefined; setNote(r?.result ? r.result : "Done."); } catch (e) { setNote("Problem: " + (e as Error).message); }
    setBusy(false); load();
  };
  const save = () => run("Saving", async () => { const i = await api.phone.save(f); setInfo(i); setF((p) => ({ ...p, twilio_token: "", phone_pin: "", email_pw: "" })); });
  const set = (k: keyof Form) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const has = info?.has;
  const st = info?.status;

  return (
    <div className="page narrow" style={{ overflow: "auto" }}>
      <h2>Phone &amp; Email</h2>
      <p className="dim">Call JARVIS from your mobile to hear your email and control this laptop, or let JARVIS call you. The laptop must be on with JARVIS open.</p>

      <section className="panel form">
        <div className="row between">
          <b>Phone line: <span className={st?.running ? "ok" : "off"}>{st?.running ? "Online" : "Off"}</span></b>
          <div className="row">
            {st?.running
              ? <button className="btn ghost" disabled={busy} onClick={() => run("Stopping", api.phone.stop)}>Stop</button>
              : <button className="btn" disabled={busy} onClick={() => run("Starting the line (about 20 seconds)", api.phone.start)}>Start</button>}
            <button className="btn" disabled={busy || !st?.running} onClick={() => run("Calling you", () => api.phone.callMe())}>Call me now</button>
          </div>
        </div>
        {st?.error && <p className="small" style={{ color: "#ffb3bb" }}>{st.error}</p>}
        {note && <p className="small">{note}</p>}
      </section>

      <section className="panel form">
        <b>1. Twilio (the phone service)</b>
        <p className="small dim">Make an account at twilio.com and buy a US number with Voice. Twilio has no Indian numbers, so your mobile is called from the US number. In Twilio open Voice → Settings → Geo permissions and enable India. Trial accounts can only call numbers you have verified and add a short message to calls.</p>
        <label>Account SID<input className="input" value={f.twilio_sid} onChange={set("twilio_sid")} placeholder="ACxxxxxxxx…" /></label>
        <label>Auth Token {has?.twilio_token && <span className="ok small">saved</span>}<input className="input" type="password" value={f.twilio_token} onChange={set("twilio_token")} placeholder={has?.twilio_token ? "Leave empty to keep" : "Paste token"} /></label>
        <label>Twilio phone number<input className="input" value={f.twilio_number} onChange={set("twilio_number")} placeholder="+15551234567" /></label>
        <label>Your mobile number (only this number can control JARVIS)<input className="input" value={f.owner_number} onChange={set("owner_number")} placeholder="+919876543210" /></label>
        <label>Secret PIN, 4–8 digits {has?.phone_pin && <span className="ok small">saved</span>}<input className="input" type="password" inputMode="numeric" value={f.phone_pin} onChange={set("phone_pin")} placeholder={has?.phone_pin ? "Leave empty to keep" : "Choose a PIN"} /></label>
      </section>

      <section className="panel form">
        <b>2. Email (read-only)</b>
        <p className="small dim">For Gmail: turn on 2-Step Verification, then create an App Password at myaccount.google.com/apppasswords and paste the 16 letters here. JARVIS can read email but never sends, deletes or marks anything read.</p>
        <label>Email address<input className="input" value={f.email_user} onChange={set("email_user")} placeholder="you@gmail.com" /></label>
        <label>App password {has?.email_pw && <span className="ok small">saved</span>}<input className="input" type="password" value={f.email_pw} onChange={set("email_pw")} placeholder={has?.email_pw ? "Leave empty to keep" : "16-letter app password"} /></label>
        <label>Mail server<input className="input" value={f.email_host} onChange={set("email_host")} /></label>
        <div className="row"><button className="btn ghost" disabled={busy} onClick={() => run("Checking email", api.phone.testEmail)}>Test email</button></div>
      </section>

      <section className="panel form">
        <label className="toggle"><input type="checkbox" checked={f.watch_email} onChange={set("watch_email")} /> Call me when an important email arrives (checked every 5 minutes)</label>
        <label className="toggle"><input type="checkbox" checked={f.autostart} onChange={set("autostart")} /> Start the phone line automatically when JARVIS opens</label>
        <div className="row"><button className="btn" disabled={busy} onClick={save}>Save settings</button></div>
        <p className="small dim">Safety: JARVIS only answers your number, asks for your PIN on the keypad, and still asks your permission by voice for risky actions (see PC Control → Permissions). Keep “Run shell commands” on Ask.</p>
      </section>
    </div>
  );
}
