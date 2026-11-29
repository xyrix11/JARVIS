import ChatView from "../components/ChatView";

export default function Research() {
  return (
    <div className="page">
      <header className="page-head"><h2>Research</h2><p>Live web search, source reading and cited summaries.</p></header>
      <ChatView mode="research" placeholder="What should I look into?" suggestions={["Compare the best budget laptops right now", "Summarise this week's major AI news", "Explain how solid-state batteries work"]} />
    </div>
  );
}
