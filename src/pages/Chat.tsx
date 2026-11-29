import ChatView from "../components/ChatView";

export default function Chat() {
  return (
    <div className="page">
      <ChatView mode="chat" suggestions={["Open ChatGPT and create an image of a neon city", "Lock my laptop", "Turn the volume up", "Remember that I prefer short answers"]} />
    </div>
  );
}
