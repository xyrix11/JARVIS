import ChatView from "../components/ChatView";

export default function Research() {
  return (
    <div className="page">
      <h2>Research</h2>
      <p className="dim">Live web search, source reading and cited summaries.</p>
      <ChatView mode="research" placeholder="What should I look into?" suggestions={["Compare the best budget laptops right now", "Summarise this week's major AI news", "Explain how solid-state batteries work and who's building them"]} />
    </div>
  );
}
