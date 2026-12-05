import { Bell, Mail } from "lucide-react";
import { useApp } from "../store";

export default function Toasts() {
  const { toasts, dismissToast, setPage } = useApp();
  return (
    <div className="toasts">
      {toasts.map((t) => (
        <button key={t.id} className="toast" onClick={() => { dismissToast(t.id); setPage("inbox"); }}>
          {t.kind === "email" ? <Mail size={16} /> : <Bell size={16} />}
          <span><small>{t.app}</small><b>{t.title}</b></span>
        </button>
      ))}
    </div>
  );
}
