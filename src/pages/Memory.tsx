import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import * as api from "../api";
import { useApp } from "../store";

export default function Memory() {
  const { settings, saveSettings } = useApp();
  const [items, setItems] = useState<api.MemoryItem[]>([]);
  const [text, setText] = useState("");
  const [filter, setFilter] = useState("");
  const [notes, setNotes] = useState("");
  const [saved, setSaved] = useState(false);
  const load = () => api.memory.list().then(setItems);
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t); }, []);
  useEffect(() => { if (settings) setNotes(settings.core_notes || ""); }, [settings?.core_notes]);
  const add = async () => { if (text.trim()) { await api.memory.add(text.trim()); setText(""); load(); } };
  const saveNotes = async () => { await saveSettings({ core_notes: notes }); setSaved(true); setTimeout(() => setSaved(false), 2500); };
  return (
    <div className="page scroll">
      <header className="page-head"><h2>Memory &amp; Core</h2><p>Teach JARVIS how to behave, and see what it has learned about you.</p></header>
      <section className="panel">
        <h4>Core notes</h4>
        <p className="small dim">Your own instructions. JARVIS reads these before every reply and always follows them. Example: “Call me Boss. Keep answers short. I'm learning Python.”</p>
        <textarea className="input notes" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Write notes for JARVIS here…" />
        <div className="row"><button className="btn" onClick={saveNotes}>Save notes</button>{saved && <span className="ok small">Saved. JARVIS will use them from now on.</span>}</div>
      </section>
      <section className="panel">
        <h4>Memories</h4>
        <p className="small dim">Facts JARVIS saved by itself when you told it something lasting. Add or erase any of them.</p>
        <div className="row"><input className="input" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} placeholder="Add a memory, e.g. “I'm building a React dashboard called Orion”" /><button className="btn" onClick={add}>Remember</button></div>
        <input className="input" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search memories" />
        <div className="list">
          {items.filter((i) => i.text.toLowerCase().includes(filter.toLowerCase())).map((i) => (
            <div className="item" key={i.id}><span>{i.text}</span><button className="icon-btn" title="Forget" onClick={async () => { await api.memory.del(i.id); load(); }}><Trash2 size={16} /></button></div>
          ))}
          {items.length === 0 && <p className="dim small">Nothing stored yet.</p>}
        </div>
      </section>
    </div>
  );
}
