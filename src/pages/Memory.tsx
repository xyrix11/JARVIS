import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import * as api from "../api";

export default function Memory() {
  const [items, setItems] = useState<api.MemoryItem[]>([]);
  const [text, setText] = useState("");
  const [filter, setFilter] = useState("");
  const load = () => api.memory.list().then(setItems);
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t); }, []);
  const add = async () => { if (text.trim()) { await api.memory.add(text.trim()); setText(""); load(); } };
  return (
    <div className="page">
      <h2>Memory</h2>
      <p className="dim">What JARVIS remembers about you and your projects. It saves things on its own when you tell it your preferences; you can add or erase anything here.</p>
      <div className="row"><input className="input" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} placeholder="Add a memory, e.g. “I'm building a React dashboard called Orion”" /><button className="btn" onClick={add}>Remember</button></div>
      <input className="input" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search memories" />
      <div className="list">
        {items.filter((i) => i.text.toLowerCase().includes(filter.toLowerCase())).map((i) => (
          <div className="item" key={i.id}><span>{i.text}</span><button className="icon-btn" title="Forget" onClick={async () => { await api.memory.del(i.id); load(); }}><Trash2 size={16} /></button></div>
        ))}
        {items.length === 0 && <p className="dim">Nothing stored yet.</p>}
      </div>
    </div>
  );
}
