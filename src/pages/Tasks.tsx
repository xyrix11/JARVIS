import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import * as api from "../api";

export default function Tasks() {
  const [items, setItems] = useState<api.TaskItem[]>([]);
  const [text, setText] = useState("");
  const load = () => api.tasks.list().then(setItems);
  useEffect(() => { load(); const t = setInterval(load, 4000); return () => clearInterval(t); }, []);
  const add = async () => { if (text.trim()) { await api.tasks.add(text.trim()); setText(""); load(); } };
  return (
    <div className="page scroll">
      <header className="page-head"><h2>Tasks</h2><p>Ask JARVIS to “add a task…” by voice or chat, or add them here.</p></header>
      <div className="row"><input className="input" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} placeholder="New task" /><button className="btn" onClick={add}>Add task</button></div>
      <div className="list">
        {items.map((i) => (
          <div className="item" key={i.id}>
            <label className={i.done ? "done" : ""}><input type="checkbox" checked={!!i.done} onChange={async (e) => { await api.tasks.toggle(i.id, e.target.checked); load(); }} /> {i.text}</label>
            <button className="icon-btn" title="Delete" onClick={async () => { await api.tasks.del(i.id); load(); }}><Trash2 size={16} /></button>
          </div>
        ))}
        {items.length === 0 && <p className="dim">All clear.</p>}
      </div>
    </div>
  );
}
