import ChatView from "../components/ChatView";
import { useApp } from "../store";

export default function Create() {
  const { settings } = useApp();
  return (
    <div className="page">
      <h2>Create</h2>
      <p className="dim">Websites, apps, code, documents and images, saved to <code>{settings?.workspace}</code>. Turn on Team mode to have all your models collaborate.</p>
      <ChatView mode="create" placeholder="What shall we build?" suggestions={["Build a single-page portfolio website with a dark theme", "Write a Python script that renames my photos by date", "Draft a one-page project proposal as a Word document", "Generate an image of a neon city at night"]} />
    </div>
  );
}
