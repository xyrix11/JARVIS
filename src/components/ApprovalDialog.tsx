import { ShieldAlert } from "lucide-react";
import { useApp } from "../store";

const LABEL: Record<string, string> = { files_read: "read or open files", files_write: "write files", shell: "run a command", open_app: "launch an app", open_url: "open a link", power: "change the power state of this PC", input: "use your keyboard or mouse", system: "control system settings" };

export default function ApprovalDialog() {
  const { approval, answerApproval } = useApp();
  if (!approval) return null;
  return (
    <div className="modal-bg">
      <div className="modal">
        <h3><ShieldAlert size={20} /> JARVIS needs your permission</h3>
        <p>It wants to <b>{LABEL[approval.category] || approval.category}</b> using <code>{approval.tool}</code>:</p>
        <pre>{JSON.stringify(approval.args, null, 2)}</pre>
        <div className="row end">
          <button className="btn ghost" onClick={() => answerApproval(false)}>Decline</button>
          <button className="btn" onClick={() => answerApproval(true)}>Allow once</button>
        </div>
      </div>
    </div>
  );
}
