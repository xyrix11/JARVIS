import { useEffect, useState } from "react";
import * as api from "../api";
import CommandBar from "../components/CommandBar";
import CoreOrb from "../components/CoreOrb";
import { useApp } from "../store";

const Item = ({ label, value, sub }: { label: string; value: string; sub?: string }) => (
  <div className="hud-item"><small>{label}</small><b>{value}</b>{sub && <em>{sub}</em>}</div>
);

export default function Home() {
  const { settings, setPage, send, busy, vstate, models, unread } = useApp();
  const [now, setNow] = useState(new Date());
  const [sys, setSys] = useState<{ cpu: number; mem_used: number; mem_total: number } | null>(null);
  const [counts, setCounts] = useState({ tasks: 0, memories: 0 });
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(t); }, []);
  useEffect(() => {
    const f = () => api.getSystem().then(setSys).catch(() => {});
    f(); const t = setInterval(f, 5000); return () => clearInterval(t);
  }, []);
  useEffect(() => {
    const f = async () => {
      try { const [t, m] = await Promise.all([api.tasks.list(), api.memory.list()]); setCounts({ tasks: t.filter((x) => !x.done).length, memories: m.length }); } catch { /* ignore */ }
    };
    f(); const t = setInterval(f, 15000); return () => clearInterval(t);
  }, []);

  const brain = models.find((m) => m.id === settings?.primary && m.connected) || models.find((m) => m.connected);
  const mode = busy ? "thinking" : vstate === "listening" ? "listening" : vstate === "speaking" ? "speaking" : "idle";
  const h = now.getHours();
  const greet = h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
  const status = busy ? "Working on it…" : vstate === "listening" ? "Listening…" : vstate === "speaking" ? "Speaking…" : vstate === "wake" ? "Say “Hey JARVIS”" : "Ready";

  return (
    <div className="home">
      <div className="hud left">
        <Item label="Time" value={now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} sub={now.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" })} />
        <Item label="Brain" value={brain ? brain.name : "Not connected"} sub={brain?.model} />
        <Item label="Voice" value={vstate === "off" ? "Off" : vstate === "wake" || vstate === "starting" ? "Listening for wake word" : vstate} />
      </div>
      <div className="home-center">
        <CoreOrb size={440} mode={mode} />
        <h2>{greet}, {settings?.user_title}.</h2>
        <p className="dim status">{status}</p>
        <CommandBar onSend={(t) => { setPage("chat"); send("chat", t); }} />
      </div>
      <div className="hud right">
        <Item label="CPU" value={sys ? `${Math.round(sys.cpu)}%` : "…"} />
        <Item label="Memory" value={sys ? `${sys.mem_used} / ${sys.mem_total} GB` : "…"} />
        <Item label="Inbox" value={unread ? `${unread} new` : "All clear"} sub={`${counts.tasks} open tasks · ${counts.memories} memories`} />
      </div>
    </div>
  );
}
