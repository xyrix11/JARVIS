export type ReactorMode = "idle" | "thinking" | "listening";

export default function ArcReactor({ size = 300, mode = "idle" }: { size?: number; mode?: ReactorMode }) {
  const t = mode === "thinking" ? 1 : mode === "listening" ? 2.2 : 6;
  const spin = (dur: number, rev = false) => (
    <animateTransform attributeName="transform" type="rotate" from={rev ? "360" : "0"} to={rev ? "0" : "360"} dur={`${dur * t / 6}s`} repeatCount="indefinite" />
  );
  return (
    <div className={`reactor ${mode}`} style={{ width: size, height: size }} aria-hidden>
      <svg viewBox="-100 -100 200 200">
        <defs>
          <radialGradient id="core" r="0.6">
            <stop offset="0" stopColor="#ffffff" />
            <stop offset="0.45" stopColor="#8df0ff" />
            <stop offset="1" stopColor="#0a8fc4" />
          </radialGradient>
        </defs>
        <g fill="none" stroke="#19d3ff" strokeLinecap="round">
          <g><circle r="94" strokeWidth="1.2" strokeDasharray="130 20 6 20" opacity=".8" />{spin(40)}</g>
          <g><circle r="86" strokeWidth="3" strokeDasharray="150 400" />{spin(14, true)}</g>
          <g><circle r="76" strokeWidth="1" strokeDasharray="1.5 5" opacity=".7" />{spin(60)}</g>
          <circle r="66" strokeWidth="2" opacity=".9" />
        </g>
        <g className="core">
          <circle r="62" fill="#04131f" stroke="#19d3ff" strokeWidth="1" />
          {Array.from({ length: 10 }, (_, i) => (
            <rect key={i} x="-8" y="-56" width="16" height="22" rx="3" fill="url(#core)" transform={`rotate(${i * 36})`} />
          ))}
          <circle r="30" fill="#031019" stroke="#8df0ff" strokeWidth="1.5" />
          <polygon points="-17,-10 17,-10 0,20" fill="url(#core)" stroke="#e8fcff" strokeWidth="2.5" strokeLinejoin="round" />
        </g>
      </svg>
    </div>
  );
}
