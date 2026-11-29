import ChatView from "../components/ChatView";
import { useApp } from "../store";

export default function Create() {
  const { settings } = useApp();
  return (
    <div className="page">
      <header className="page-head"><h2>Create</h2><p>Everything JARVIS makes appears right in the chat and is saved to <code>{settings?.workspace}</code>.</p></header>
      <ChatView mode="create" placeholder="What shall we build?" suggestions={["Build a single-page portfolio website with a dark theme", "Write a Python script that renames my photos by date", "Draft a one-page project proposal as a Word document", "Generate an image of a mountain at sunrise"]} />
    </div>
  );
}
