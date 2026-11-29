import { ReactNode } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { CheckSquare, Code2, Database, Home as HomeIcon, Layers, MessageSquare, Minus, Monitor, Phone as PhoneIcon, Search, Settings as Cog, Square, X } from "lucide-react";
import { AppProvider, Page, useApp } from "./store";
import ApprovalDialog from "./components/ApprovalDialog";
import ArcReactor from "./components/ArcReactor";
import Home from "./pages/Home";
import Chat from "./pages/Chat";
import Models from "./pages/Models";
import Research from "./pages/Research";
import Create from "./pages/Create";
import PcControl from "./pages/PcControl";
import Memory from "./pages/Memory";
import PhonePage from "./pages/Phone";
import Tasks from "./pages/Tasks";
import Settings from "./pages/Settings";

const NAV: [Page, string, ReactNode][] = [
  ["home", "Home", <HomeIcon size={20} />], ["chat", "Chat", <MessageSquare size={20} />], ["models", "AI Models", <Layers size={20} />],
  ["research", "Research", <Search size={20} />], ["create", "Create", <Code2 size={20} />], ["pc", "PC Control", <Monitor size={20} />],
  ["phone", "Phone", <PhoneIcon size={20} />], ["memory", "Memory", <Database size={20} />], ["tasks", "Tasks", <CheckSquare size={20} />], ["settings", "Settings", <Cog size={20} />],
];
const PAGES: Record<Page, () => JSX.Element | null> = { home: Home, chat: Chat, models: Models, research: Research, create: Create, pc: PcControl, phone: PhonePage, memory: Memory, tasks: Tasks, settings: Settings };

const win = () => { try { return getCurrentWindow(); } catch { return null; } };

function Shell() {
  const { ready, fatal, page, setPage, vstate, busy } = useApp();
  const Page = PAGES[page];
  const mode = busy ? "thinking" : vstate === "listening" ? "listening" : "idle";
  return (
    <div className="app">
      <div className="titlebar" data-tauri-drag-region>
        <button onClick={() => win()?.minimize()}><Minus size={16} /></button>
        <button onClick={() => win()?.toggleMaximize()}><Square size={13} /></button>
        <button className="close" onClick={() => win()?.close()}><X size={16} /></button>
      </div>
      <nav className="sidebar">
        <div className="brand"><ArcReactor size={46} mode={mode} /><div><b>JARVIS</b><small>AI Assistant</small></div></div>
        {NAV.map(([id, label, icon]) => (
          <button key={id} className={`nav ${page === id ? "active" : ""}`} onClick={() => setPage(id)}>{icon}{label}</button>
        ))}
        <div className="listen"><span className={`dot ${vstate !== "off" ? "on" : ""}`} />{vstate === "wake" ? "Always listening…" : vstate === "listening" ? "Listening to you…" : "Voice off"}</div>
      </nav>
      <main className="main">
        {fatal ? <div className="fatal"><h2>JARVIS can't reach its backend</h2><p>{fatal}</p></div> : !ready ? <div className="fatal"><ArcReactor size={160} mode="thinking" /><p>Starting systems…</p></div> : <Page />}
      </main>
      <ApprovalDialog />
    </div>
  );
}

export default function App() { return <AppProvider><Shell /></AppProvider>; }
