import ChatView from "../components/ChatView";

export default function Chat() {
  return (
    <div className="page">
      <h2>Chat</h2>
      <ChatView mode="chat" suggestions={["What's on my task list?", "Open YouTube and find a lo-fi playlist", "Remember that I prefer dark mode in every app", "Give me a witty pep talk"]} />
    </div>
  );
}
