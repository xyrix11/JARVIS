import { useState } from "react";
import { Mic, Send, Sparkles } from "lucide-react";
import { useApp } from "../store";

export default function CommandBar({ onSend, placeholder = "Ask JARVIS anything…" }: { onSend: (t: string) => void; placeholder?: string }) {
  const [v, setV] = useState("");
  const { busy, voice, vstate } = useApp();
  const submit = () => { if (v.trim() && !busy) { onSend(v.trim()); setV(""); } };
  const listening = vstate === "listening";
  return (
    <div className="cmdbar">
      <Sparkles size={18} className="dim" />
      <input value={v} placeholder={listening ? "Listening…" : placeholder} onChange={(e) => setV(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && submit()} />
      <button className={`icon-btn mic ${listening ? "on" : ""}`} title={voice?.supported ? "Speak" : "Speech not available"}
        disabled={!voice?.supported} onClick={() => voice?.pushToTalk()}><Mic size={18} /></button>
      <button className="icon-btn" onClick={submit} disabled={busy || !v.trim()} title="Send"><Send size={18} /></button>
    </div>
  );
}
