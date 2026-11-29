import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./styles.css";

class Boundary extends React.Component<{ children: React.ReactNode }, { err: string }> {
  state = { err: "" };
  static getDerivedStateFromError(e: Error) { return { err: e.message }; }
  render() {
    return this.state.err ? (
      <div style={{ height: "100%", display: "grid", placeContent: "center", textAlign: "center", gap: 12, color: "#f6efe4" }}>
        <h2>Something went wrong, but JARVIS is still running.</h2>
        <p style={{ color: "#a89a84" }}>{this.state.err}</p>
        <button className="btn" style={{ justifySelf: "center" }} onClick={() => location.reload()}>Reload</button>
      </div>
    ) : this.props.children;
  }
}

ReactDOM.createRoot(document.getElementById("root")!).render(<Boundary><App /></Boundary>);
