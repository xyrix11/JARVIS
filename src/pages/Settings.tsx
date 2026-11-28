import { useApp } from "../store";

const HUMOUR = ["Strictly business", "Dry", "Witty", "Sardonic"];

export default function Settings() {
  const { settings, saveSettings, setPage, voice, voiceNote } = useApp();
  if (!settings) return null;
  return (
    <div className="page narrow">
      <h2>Settings</h2>
      <section className="panel form">
        <label>What should JARVIS call you?<input className="input" defaultValue={settings.user_title} onBlur={(e) => saveSettings({ user_title: e.target.value.trim() || "Sir" })} /></label>
        <label>Personality: <b>{HUMOUR[settings.humour]}</b><input type="range" min={0} max={3} value={settings.humour} onChange={(e) => saveSettings({ humour: +e.target.value })} /></label>
        <label>Workspace folder (where JARVIS saves what it creates)<input className="input" defaultValue={settings.workspace} onBlur={(e) => saveSettings({ workspace: e.target.value.trim() })} /></label>
      </section>
      <section className="panel form">
        <label className="toggle"><input type="checkbox" checked={settings.wake_word} disabled={!voice?.supported} onChange={(e) => saveSettings({ wake_word: e.target.checked })} /> Listen for “Hey JARVIS”</label>
        <label className="toggle"><input type="checkbox" checked={settings.speak} onChange={(e) => saveSettings({ speak: e.target.checked })} /> Speak replies aloud</label>
        {voiceNote && <p className="small dim">{voiceNote}</p>}
      </section>
      <section className="panel form">
        <div className="row between"><span>API connections and the model that leads the JARVIS Brain</span><button className="btn" onClick={() => setPage("models")}>Open AI Models</button></div>
        <div className="row between"><span>What JARVIS may do on this PC</span><button className="btn" onClick={() => setPage("pc")}>Open permissions</button></div>
      </section>
    </div>
  );
}
