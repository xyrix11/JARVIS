import { useEffect, useState } from "react";
import { FileCode, FileImage, FileText, FolderOpen, Globe, ExternalLink, Eye, Film, Music } from "lucide-react";
import * as api from "../api";

const fmt = (n: number) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

export default function FileCard({ f }: { f: api.FileRef }) {
  const [url, setUrl] = useState("");
  const [text, setText] = useState<string | null>(null);
  const [note, setNote] = useState("");

  useEffect(() => {
    let u = "";
    if (f.kind === "image") api.fileBlobUrl(f.path).then((x) => { u = x; setUrl(x); }).catch(() => {});
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [f.path, f.kind]);

  const act = async (path: string) => {
    try { const r = await api.pcAction("open_path", { path }); if (!/^Opened/.test(r.result)) setNote(r.result); } catch (e) { setNote(String((e as Error).message)); }
  };
  const folder = f.path.replace(/[\\/][^\\/]*$/, "");
  const Icon = f.kind === "image" ? FileImage : f.kind === "video" ? Film : f.kind === "audio" ? Music : f.kind === "html" ? Globe : f.kind === "code" ? FileCode : FileText;
  const canOpen = ["image", "video", "audio", "html", "doc"].includes(f.kind);
  const canPreview = f.kind === "code" || f.kind === "html";

  return (
    <div className="filecard">
      {f.kind === "image" && url && <img src={url} alt={f.name} />}
      <div className="filecard-bar">
        <Icon size={18} className="cyan" />
        <div className="filecard-name"><b>{f.name}</b><small>{fmt(f.size)}</small></div>
        <div className="filecard-actions">
          {canOpen && <button onClick={() => act(f.path)} title="Open"><ExternalLink size={15} /> Open</button>}
          {canPreview && <button onClick={async () => setText(text === null ? (await api.fileText(f.path).then((r) => r.text).catch(() => "(no preview)")) : null)}><Eye size={15} /> {text === null ? "Preview" : "Hide"}</button>}
          <button onClick={() => act(folder)} title="Show folder"><FolderOpen size={15} /> Folder</button>
        </div>
      </div>
      {text !== null && <pre className="filecard-pre">{text}</pre>}
      {note && <small className="dim" style={{ padding: "0 12px 8px" }}>{note}</small>}
    </div>
  );
}
