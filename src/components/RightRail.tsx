import { useEffect, useState } from "react";
import { Brain, ChevronRight, Cpu, Database, Mic, Monitor } from "lucide-react";
import { getSystem } from "../api";
import { useApp } from "../store";

export default function RightRail() {
  const { models, settings, setPage, vstate, busy } = useApp();
  const [sys, setSys] = useState<{ mem_used: number; cpu: number } | null>(null);
  useEffect(() => {
    const f = () => getSystem().then(setSys).catch(() => {});
    f();
    const t = setInterval(f, 5000);
    return () => clearInterval(t);
  }, []);
  const online = models.some((m) => m.connected);
  const primary = models.find((m) => m.id === settings?.primary && m.connected) || models.find((m) => m.connected);
  return (
    <aside className="rail">
      <section className="panel">
        <h4>AI Models</h4>
        {models.map((m) => (
          <button key={m.id} className="model-row" onClick={() => setPage("models")}>
            <span className={`logo ${m.id}`}>{m.name[0]}</span>
            <span><b>{m.name}</b><small className={m.connected ? "ok" : "off"}>● {m.connected ? "Connected" : "Not connected"}</small></span>
            <ChevronRight size={16} />
          </button>
        ))}
      </section>
      <section className="panel brain">
        <Brain size={34} className="cyan" />
        <div>
          <h4>JARVIS Brain</h4>
          <small className={online ? "ok" : "off"}>● {online ? `Online · led by ${primary?.name}` : "Offline"}</small>
        </div>
        <div className={`wave ${busy ? "busy" : ""}`}>{Array.from({ length: 18 }, (_, i) => <i key={i} style={{ animationDelay: `${i * 70}ms` }} />)}</div>
      </section>
      <section className="panel">
        <h4><Monitor size={16} /> System Status</h4>
        <div className="stat"><span><Cpu size={14} /> PC Control</span><b className="ok">Ready</b></div>
        <div className="stat"><span><Database size={14} /> Memory</span><b>{sys ? `${sys.mem_used} GB` : "…"}</b></div>
        <div className="stat"><span><Mic size={14} /> Voice (Hey JARVIS)</span><b className={vstate === "off" ? "off" : "ok"}>{vstate === "wake" ? "Listening" : vstate === "listening" ? "Hearing you" : "Off"}</b></div>
      </section>
    </aside>
  );
}
