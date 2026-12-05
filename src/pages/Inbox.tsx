import { useState } from "react";
import { Bell, Mail, Volume2 } from "lucide-react";
import { useApp } from "../store";

export default function Inbox() {
  const { feed, voice, setPage } = useApp();
  const [tab, setTab] = useState<"all" | "notification" | "email">("all");
  const items = feed.filter((i) => tab === "all" || i.kind === tab);
  const say = (i: (typeof feed)[number]) => voice?.speak(i.kind === "email" ? `Email from ${i.app}. ${i.title}.` : `${i.app}: ${i.title}. ${i.body}`);
  return (
    <div className="page scroll narrow">
      <header className="page-head row between">
        <div><h2>Inbox</h2><p>Notifications from your apps and social media, and new email.</p></div>
        <button className="btn ghost sm" disabled={!items.length} onClick={() => voice?.speak(items.slice(0, 5).map((i) => `${i.app}: ${i.title}. ${i.body}`).join(" Next. "))}><Volume2 size={14} /> Read latest aloud</button>
      </header>
      <div className="tabs">
        {(["all", "notification", "email"] as const).map((t) => <button key={t} className={`tab ${tab === t ? "active" : ""}`} onClick={() => setTab(t)}>{t === "all" ? "All" : t === "notification" ? "Notifications" : "Email"}</button>)}
      </div>
      {items.length === 0 ? (
        <div className="empty"><p>Nothing yet. Switch on “Read Windows notifications” and “Announce new emails” in Settings. Instagram, Facebook, WhatsApp and other sites show up here when they send a Windows notification (allow notifications for the site in Chrome or Edge).</p>
          <button className="btn" onClick={() => setPage("settings")}>Open Settings</button></div>
      ) : (
        <div className="list">
          {items.map((i) => (
            <div className="item feed" key={i.id}>
              <span className="feed-icon">{i.kind === "email" ? <Mail size={18} /> : <Bell size={18} />}</span>
              <span className="feed-text"><small className="dim">{i.app} · {new Date(i.ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</small><b>{i.title}</b>{i.body && <span className="dim">{i.body}</span>}</span>
              <button className="icon-btn" title="Read aloud" onClick={() => say(i)}><Volume2 size={16} /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
