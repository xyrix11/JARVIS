import { useEffect, useState } from "react";
import { GraduationCap, Volume2 } from "lucide-react";
import * as api from "../api";
import Scene3D from "../components/Scene3D";
import { useApp } from "../store";

const IDEAS = ["The solar system", "How a water molecule is built", "How an animal cell works", "How a linked list works", "The structure of an atom"];

export default function Learn() {
  const { voice } = useApp();
  const [topic, setTopic] = useState("");
  const [level, setLevel] = useState("Beginner");
  const [lesson, setLesson] = useState<api.Lesson | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [past, setPast] = useState<{ id: number; topic: string }[]>([]);
  const [picked, setPicked] = useState<Record<number, number>>({});

  const loadPast = () => api.lessons.list().then(setPast).catch(() => {});
  useEffect(() => { loadPast(); }, []);

  const teach = async (t = topic) => {
    if (!t.trim() || busy) return;
    setBusy(true); setErr(""); setPicked({});
    try { setLesson(await api.lessons.make(t.trim(), level)); loadPast(); }
    catch (e) { setErr((e as Error).message); }
    setBusy(false);
  };
  const score = lesson ? lesson.quiz.filter((q, i) => picked[i] === q.answer).length : 0;

  return (
    <div className="page learn">
      <div className="learn-bar">
        <GraduationCap size={20} className="cyan" />
        <input className="input" value={topic} onChange={(e) => setTopic(e.target.value)} onKeyDown={(e) => e.key === "Enter" && teach()} placeholder="What do you want to learn? e.g. How does a black hole work?" />
        <select value={level} onChange={(e) => setLevel(e.target.value)}><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select>
        <button className="btn" disabled={busy || !topic.trim()} onClick={() => teach()}>{busy ? "Building…" : "Teach me"}</button>
      </div>
      {err && <p className="small" style={{ color: "#ffb3bb" }}>{err}</p>}

      {!lesson && !busy && (
        <div className="empty">
          <p>Pick a topic and JARVIS builds an interactive 3D model, a short lesson and a quiz.</p>
          <div className="chips center">{IDEAS.map((i) => <button key={i} className="chip" onClick={() => { setTopic(i); teach(i); }}>{i}</button>)}</div>
          {past.length > 0 && <><small className="dim" style={{ marginTop: 14 }}>Earlier lessons</small>
            <div className="chips center">{past.slice(0, 8).map((p) => <button key={p.id} className="chip" onClick={async () => { setBusy(true); try { setLesson(await api.lessons.get(p.id)); setPicked({}); } catch (e) { setErr((e as Error).message); } setBusy(false); }}>{p.topic}</button>)}</div></>}
        </div>
      )}
      {busy && <div className="empty"><div className="pulse" style={{ width: 14, height: 14 }} /><p>Building your lesson. This takes 10 to 30 seconds…</p></div>}

      {lesson && !busy && (
        <div className="learn-body">
          <div className="learn-3d">
            <Scene3D objects={lesson.scene.objects} links={lesson.scene.links} />
            <small className="dim">Drag to rotate · scroll to zoom</small>
          </div>
          <div className="learn-text">
            <h3>{lesson.title}</h3>
            <p className="dim">{lesson.summary} <button className="icon-btn inline" title="Read aloud" onClick={() => voice?.speak(`${lesson.title}. ${lesson.summary} ` + lesson.steps.map((s) => s.text).join(" "))}><Volume2 size={16} /></button></p>
            {lesson.steps.map((s, i) => <div className="lstep" key={i}><b>{i + 1}. {s.heading}</b><p>{s.text}</p></div>)}
            {lesson.quiz.length > 0 && (
              <div className="quiz">
                <h4>Quick quiz {Object.keys(picked).length === lesson.quiz.length && <span className="ok small"> You got {score} of {lesson.quiz.length}</span>}</h4>
                {lesson.quiz.map((q, qi) => (
                  <div key={qi} className="q">
                    <p>{q.q}</p>
                    {q.options.map((o, oi) => {
                      const chosen = picked[qi] !== undefined;
                      const cls = chosen ? (oi === q.answer ? "right" : picked[qi] === oi ? "wrong" : "") : "";
                      return <button key={oi} className={`opt ${cls}`} disabled={chosen} onClick={() => setPicked({ ...picked, [qi]: oi })}>{o}</button>;
                    })}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
