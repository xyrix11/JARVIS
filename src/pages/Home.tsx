import { Code2, Database, Monitor, Search } from "lucide-react";
import ArcReactor from "../components/ArcReactor";
import CommandBar from "../components/CommandBar";
import RightRail from "../components/RightRail";
import { Page, useApp } from "../store";

const CARDS: [Page, string, string, JSX.Element][] = [
  ["pc", "Control PC", "Open, run, automate", <Monitor size={26} />],
  ["research", "Research", "Find & analyze", <Search size={26} />],
  ["create", "Create", "Apps, websites, code", <Code2 size={26} />],
  ["memory", "Memory", "Your knowledge hub", <Database size={26} />],
];

export default function Home() {
  const { settings, setPage, send, busy, vstate } = useApp();
  const h = new Date().getHours();
  const greet = h < 12 ? "Good Morning" : h < 17 ? "Good Afternoon" : "Good Evening";
  return (
    <div className="home">
      <div className="home-center">
        <ArcReactor size={300} mode={busy ? "thinking" : vstate === "listening" ? "listening" : "idle"} />
        <h1 className="wordmark">JARVIS</h1>
        <p className="tag">Your Personal AI Operating System</p>
        <h2>{greet}, {settings?.user_title}.</h2>
        <p className="dim">How can I assist you today?</p>
        <div className="cards">
          {CARDS.map(([p, t, s, icon]) => (
            <button key={t} className="card" onClick={() => setPage(p)}>{icon}<b>{t}</b><small>{s}</small></button>
          ))}
        </div>
        <CommandBar onSend={(t) => { setPage("chat"); send("chat", t); }} />
      </div>
      <RightRail />
    </div>
  );
}
