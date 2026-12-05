import { useEffect, useRef } from "react";
import ReactMarkdown from "react-markdown";
import { Check, Copy, Loader2, Users, X } from "lucide-react";
import { openExternal } from "../api";
import { Mode, useApp } from "../store";
import CommandBar from "./CommandBar";
import FileCard from "./FileCard";

export default function ChatView({ mode, suggestions, placeholder, teamToggle = true }: { mode: Mode; suggestions: string[]; placeholder?: string; teamToggle?: boolean }) {
  const { msgs, send, busy, team, setTeam, settings } = useApp();
  const list = msgs[mode];
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [list]);

  return (
    <div className="chat">
      <div className="chat-scroll">
        {list.length === 0 && (
          <div className="empty">
            <div className="avatar big">J</div>
            <h3>At your service, {settings?.user_title}.</h3>
            <p>Pick a starting point or type your own request.</p>
            <div className="chips">{suggestions.map((s) => <button key={s} className="chip" onClick={() => send(mode, s)}>{s}</button>)}</div>
          </div>
        )}
        {list.map((m) =>
          m.role === "user" ? (
            <div key={m.id} className="msg user">{m.text}</div>
          ) : (
            <div key={m.id} className="msg assistant">
              <div className="avatar">J</div>
              <div className={`bubble ${m.error ? "err" : ""}`}>
                {m.steps.length > 0 && (
                  <div className="steps">
                    {m.steps.map((s, i) => (
                      <span key={i} className={`step ${s.state}`}>
                        {s.state === "run" ? <Loader2 size={12} className="spin" /> : s.state === "ok" ? <Check size={12} /> : <X size={12} />}
                        {s.name}<em>{s.detail}</em>
                      </span>
                    ))}
                  </div>
                )}
                {m.text ? (
                  <ReactMarkdown components={{ a: ({ href, children }) => <a href={href} onClick={(e) => { e.preventDefault(); if (href) openExternal(href); }}>{children}</a> }}>{m.text}</ReactMarkdown>
                ) : (
                  <div className="status"><span className="pulse" />{m.status}</div>
                )}
                {m.files.map((f) => <FileCard key={f.path} f={f} />)}
                {m.text && !m.error && <button className="copy" title="Copy" onClick={() => navigator.clipboard.writeText(m.text)}><Copy size={13} /></button>}
              </div>
            </div>
          ),
        )}
        <div ref={end} />
      </div>
      <div className="chat-foot">
        {teamToggle && (
          <button className={`team ${team ? "on" : ""}`} onClick={() => setTeam(!team)} title="Let all connected models draft, review and merge each other's work">
            <Users size={14} /> Team mode {team ? "on" : "off"}
          </button>
        )}
        <CommandBar onSend={(t) => send(mode, t)} placeholder={placeholder} />
        {busy && <small className="dim">JARVIS is working…</small>}
      </div>
    </div>
  );
}
