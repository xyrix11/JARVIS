import { Code2, Database, Monitor, Search } from "lucide-react";
import ArcReactor from "../components/ArcReactor";
import CommandBar from "../components/CommandBar";
import RightRail from "../components/RightRail";
import { Page, useApp } from "../store";

const CARDS: [Page, string, string, JSX.Element][] = [
  ["pc", "Control PC", "Apps, power, volume", <Monitor size={24} />],
  ["research", "Research", "Search & summarise", <Search size={24} />],
  ["create", "Create", "Code, images, docs", <Code2 size={24} />],
  ["memory", "Memory & Core", "Notes it always follows", <Database size={24} />],
];
const TRY = ["Open ChatGPT and create an image of a neon city", "Lock my laptop", "What's using the most memory?", "Take a screenshot", "Check my new email"];

export default function Home() {
  const { settings, setPage, send, busy, vstate } = useApp();
  const h = new Date().getHours();
  const greet = h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
  const go = (t: string) => { setPage("chat"); send("chat", t); };
  return (
    <div className="home">
      <div className="home-center">
        <ArcReactor size={220} mode={busy ? "thinking" : vstate === "listening" ? "listening" : "idle"} />
        <h1 className="wordmark">JARVIS</h1>
        <h2>{greet}, {settings?.user_title}.</h2>
        <p className="dim">What would you like me to do?</p>
        <CommandBar onSend={go} />
        <div className="chips center">{TRY.map((t) => <button key={t} className="chip" onClick={() => go(t)}>{t}</button>)}</div>
        <div className="cards">
          {CARDS.map(([p, t, s, icon]) => (
            <button key={t} className="card" onClick={() => setPage(p)}>{icon}<b>{t}</b><small>{s}</small></button>
          ))}
        </div>
      </div>
      <RightRail />
    </div>
  );
}
