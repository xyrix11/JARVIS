import ChatView from "../components/ChatView";

export default function Chat() {
  return (
    <div className="page">
      <ChatView mode="chat" suggestions={["Open ChatGPT and create an image of a neon city", "Look at my screen and tell me what is open", "Edit my latest photo: make it black and white", "Remember that I prefer short answers"]} />
    </div>
  );
}
