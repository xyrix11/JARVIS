// Wake word ("Hey JARVIS"), push-to-talk and spoken replies, via the WebView's Web Speech API.
export type VState = "off" | "wake" | "listening";

export class Voice {
  supported: boolean;
  private C: any;
  private rec: any = null;
  private state: VState = "off";
  private wakeOn = false;
  private muted = false;

  constructor(
    private onCommand: (t: string) => void,
    private onState: (s: VState) => void,
    private onError: (m: string) => void,
  ) {
    this.C = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    this.supported = !!this.C;
  }

  mute(m: boolean) { this.muted = m; }

  setWake(on: boolean) {
    this.wakeOn = on;
    if (!this.supported) return;
    if (on && this.state === "off") this.begin("wake");
    if (!on && this.state === "wake") this.begin("off");
  }

  pushToTalk() { if (this.supported) this.begin("listening"); }

  private stop() {
    const r = this.rec;
    this.rec = null;
    try { r?.abort(); } catch { /* ignore */ }
  }

  private begin(mode: VState) {
    this.stop();
    this.state = mode;
    this.onState(mode);
    if (mode !== "off") this.spin();
  }

  private spin() {
    const r = new this.C();
    r.lang = "en-US";
    r.continuous = this.state === "wake";
    r.interimResults = false;
    r.onresult = (ev: any) => {
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        if (ev.results[i].isFinal) this.handle(String(ev.results[i][0].transcript).trim());
      }
    };
    r.onerror = (e: any) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        this.wakeOn = false;
        this.begin("off");
        this.onError("Microphone or speech service unavailable. Voice is disabled; typing still works.");
      }
    };
    r.onend = () => {
      if (this.rec !== r) return;
      this.rec = null;
      if (this.state === "wake") setTimeout(() => this.state === "wake" && !this.rec && this.spin(), 300);
      else if (this.state === "listening") this.begin(this.wakeOn ? "wake" : "off");
    };
    this.rec = r;
    try { r.start(); } catch { /* already started */ }
  }

  private handle(text: string) {
    if (this.muted || !text) return;
    if (this.state === "listening") { this.onCommand(text); return; }
    const m = text.match(/\b(?:hey|hay|hi|ok|okay)[ ,]+(?:jarvis|jarvas)\b[,.!?]?\s*(.*)$/i);
    if (!m) return;
    const rest = m[1].trim();
    if (rest) this.onCommand(rest);
    else this.begin("listening");
  }
}

let voiceCache: SpeechSynthesisVoice | null = null;
function pickVoice() {
  if (voiceCache) return voiceCache;
  const vs = speechSynthesis.getVoices();
  voiceCache =
    vs.find((v) => /en-GB/i.test(v.lang) && /(ryan|george|daniel|male)/i.test(v.name)) ||
    vs.find((v) => /en-GB/i.test(v.lang)) || vs.find((v) => /^en/i.test(v.lang)) || null;
  return voiceCache;
}

export function speak(text: string, hooks?: { onStart: () => void; onEnd: () => void }) {
  if (!("speechSynthesis" in window)) return;
  const clean = text.replace(/```[\s\S]*?```/g, " code omitted. ").replace(/[*_`#>]/g, "").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").slice(0, 600);
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(clean);
  const v = pickVoice();
  if (v) u.voice = v;
  u.rate = 1.02;
  u.pitch = 0.9;
  u.onstart = () => hooks?.onStart();
  u.onend = u.onerror = () => hooks?.onEnd();
  speechSynthesis.speak(u);
}
