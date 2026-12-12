import { ReactNode } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Bell, CheckSquare, Code2, Database, GraduationCap, Home as HomeIcon, Layers, MessageSquare, Minus, Monitor, Search, Settings as Cog, Square, X } from "lucide-react";
import { AppProvider, Page, useApp } from "./store";
import ApprovalDialog from "./components/ApprovalDialog";
import CoreOrb from "./components/CoreOrb";
import Home from "./pages/Home";
import Chat from "./pages/Chat";
import Models from "./pages/Models";
import Research from "./pages/Research";
import Create from "./pages/Create";
import PcControl from "./pages/PcControl";
import Memory from "./pages/Memory";
import Tasks from "./pages/Tasks";
import Settings from "./pages/Settings";
import Learn from "./pages/Learn";
import Inbox from "./pages/Inbox";
import Toasts from "./components/Toasts";

const NAV: [Page, string, ReactNode][] = [
  ["home", "Home", <HomeIcon size={20} />], ["chat", "Chat", <MessageSquare size={20} />], ["research", "Research", <Search size={20} />],
  ["create", "Create", <Code2 size={20} />], ["learn", "3D Learn", <GraduationCap size={20} />], ["inbox", "Inbox", <Bell size={20} />], ["pc", "PC Control", <Monitor size={20} />], ["tasks", "Tasks", <CheckSquare size={20} />],
  ["memory", "Memory & Core notes", <Database size={20} />], ["models", "AI Models", <Layers size={20} />], ["settings", "Settings", <Cog size={20} />],
];
const PAGES: Record<Page, () => JSX.Element | null> = { home: Home, chat: Chat, models: Models, research: Research, create: Create, pc: PcControl, memory: Memory, tasks: Tasks, settings: Settings, learn: Learn, inbox: Inbox };
const win = () => { try { return getCurrentWindow(); } catch { return null; } };

function Shell() {
  const { ready, fatal, page, setPage, vstate, busy, models, unread, settings } = useApp();
  const Current = PAGES[page];
  const mode = busy ? "thinking" : vstate === "listening" ? "listening" : vstate === "speaking" ? "speaking" : "idle";
  return (
    <div className="app">
      <nav className="rail-nav">
        <div className="rail-logo"><CoreOrb size={44} mode={mode} /></div>
        <div className="rail-items">
          {NAV.map(([id, label, icon]) => (
            <button key={id} className={`rail-btn ${page === id ? "active" : ""}`} title={label} onClick={() => setPage(id)}>{icon}{id === "inbox" && unread > 0 && <span className="badge">{unread > 9 ? "9+" : unread}</span>}</button>
          ))}
        </div>
        <div className="rail-status" title={models.some((m) => m.connected) ? "AI connected" : "No AI model connected"}>
          <span className={`dot ${models.some((m) => m.connected) ? "on" : ""}`} />
          <span className={`dot ${vstate === "wake" || vstate === "listening" ? "on" : ""}`} title="Voice" />
        </div>
      </nav>
      <div className="content">
        <div className="topbar" data-tauri-drag-region>
          {settings?.full_control_chat && <span className="fc-chip" title="JARVIS acts without asking. Change it in PC Control.">FULL CONTROL</span>}
          <div className="winctl">
            <button onClick={() => win()?.minimize()}><Minus size={16} /></button>
            <button onClick={() => win()?.toggleMaximize()}><Square size={13} /></button>
            <button className="close" onClick={() => win()?.close()}><X size={16} /></button>
          </div>
        </div>
        <main className="page-body">
          {fatal ? <div className="fatal"><h2>JARVIS can't reach its backend</h2><p>{fatal}</p></div>
            : !ready ? <div className="fatal"><CoreOrb size={220} mode="thinking" /><p>Starting systems…</p></div>
            : <Current />}
        </main>
      </div>
      <Toasts />
      <ApprovalDialog />
    </div>
  );
}

export default function App() { return <AppProvider><Shell /></AppProvider>; }
