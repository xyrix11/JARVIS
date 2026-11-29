import { ReactNode } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { CheckSquare, Code2, Database, Home as HomeIcon, Layers, MessageSquare, Minus, Monitor, Search, Settings as Cog, Square, X } from "lucide-react";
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
import Tasks from "./pages/Tasks";
import Settings from "./pages/Settings";

const GROUPS: { label: string; items: [Page, string, ReactNode][] }[] = [
  { label: "Workspace", items: [["home", "Home", <HomeIcon size={18} />], ["chat", "Chat", <MessageSquare size={18} />], ["research", "Research", <Search size={18} />], ["create", "Create", <Code2 size={18} />]] },
  { label: "Computer", items: [["pc", "PC Control", <Monitor size={18} />], ["tasks", "Tasks", <CheckSquare size={18} />], ["memory", "Memory & Core", <Database size={18} />]] },
  { label: "System", items: [["models", "AI Models", <Layers size={18} />], ["settings", "Settings", <Cog size={18} />]] },
];
const TITLES: Record<Page, string> = { home: "Home", chat: "Chat", research: "Research", create: "Create", pc: "PC Control", tasks: "Tasks", memory: "Memory & Core", models: "AI Models", settings: "Settings" };
const PAGES: Record<Page, () => JSX.Element | null> = { home: Home, chat: Chat, models: Models, research: Research, create: Create, pc: PcControl, memory: Memory, tasks: Tasks, settings: Settings };

const win = () => { try { return getCurrentWindow(); } catch { return null; } };

function Shell() {
  const { ready, fatal, page, setPage, vstate, busy, models, settings } = useApp();
  const Current = PAGES[page];
  const mode = busy ? "thinking" : vstate === "listening" ? "listening" : "idle";
  const brain = models.find((m) => m.id === settings?.primary && m.connected) || models.find((m) => m.connected);
  return (
    <div className="app">
      <nav className="sidebar">
        <div className="brand"><ArcReactor size={40} mode={mode} /><div><b>JARVIS</b><small>Personal AI OS</small></div></div>
        {GROUPS.map((g) => (
          <div key={g.label}>
            <div className="nav-label">{g.label}</div>
            {g.items.map(([id, label, icon]) => (
              <button key={id} className={`nav ${page === id ? "active" : ""}`} onClick={() => setPage(id)}>{icon}{label}</button>
            ))}
          </div>
        ))}
        <div className="side-foot">
          <div className="row"><span className={`dot ${brain ? "on" : ""}`} /><span>{brain ? `Brain: ${brain.name}` : "No model connected"}</span></div>
          <div className="row"><span className={`dot ${vstate !== "off" ? "on" : ""}`} /><span>{vstate === "wake" ? "Listening for “Hey JARVIS”" : vstate === "listening" ? "Listening to you…" : "Voice off"}</span></div>
        </div>
      </nav>
      <div className="content">
        <div className="topbar" data-tauri-drag-region>
          <span className="topbar-title" data-tauri-drag-region>{TITLES[page]}</span>
          <div className="winctl">
            <button onClick={() => win()?.minimize()}><Minus size={16} /></button>
            <button onClick={() => win()?.toggleMaximize()}><Square size={13} /></button>
            <button className="close" onClick={() => win()?.close()}><X size={16} /></button>
          </div>
        </div>
        <main className="page-body">
          {fatal ? <div className="fatal"><h2>JARVIS can't reach its backend</h2><p>{fatal}</p></div>
            : !ready ? <div className="fatal"><ArcReactor size={150} mode="thinking" /><p>Starting systems…</p></div>
            : <Current />}
        </main>
      </div>
      <ApprovalDialog />
    </div>
  );
}

export default function App() { return <AppProvider><Shell /></AppProvider>; }
