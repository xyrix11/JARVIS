// Voice client. All listening and speaking happens in the backend through Windows' own speech engine,
// so it does not depend on the browser. This class just starts it, polls events, and forwards commands.
import * as api from "./api";

export type VState = "off" | "starting" | "wake" | "listening" | "thinking" | "speaking";

function beep() {
  try {
    const ac = new AudioContext();
    const o = ac.createOscillator(), g = ac.createGain();
    o.frequency.value = 880; g.gain.value = 0.06;
    o.connect(g); g.connect(ac.destination);
    o.start(); o.stop(ac.currentTime + 0.12);
  } catch { /* no audio context */ }
}

export class Voice {
  supported = true;
  state: VState = "off";
  private after = 0;
  private on = false;
  private timer: number | undefined;
  private startedAt = 0;

  constructor(private onCommand: (t: string) => void, private onState: (s: VState) => void, private onNote: (m: string) => void) {}

  async start() {
    if (this.on) return;
    this.on = true;
    this.startedAt = Date.now();
    try { await api.voice.start(); this.onNote(""); this.loop(); }
    catch (e) { this.on = false; this.onNote("Voice could not start: " + (e as Error).message); this.set("off"); }
  }

  stop() {
    this.on = false;
    window.clearTimeout(this.timer);
    api.voice.stop().catch(() => {});
    this.set("off");
  }

  setWake(on: boolean) { if (on) this.start(); else this.stop(); }

  async pushToTalk() {
    if (!this.on) await this.start();
    api.voice.ptt().catch((e) => this.onNote(String(e.message)));
  }

  speak(text: string) { api.voice.speak(text).catch(() => {}); }
  stopSpeaking() { api.voice.stopSpeaking().catch(() => {}); }

  private set(s: VState) { if (s !== this.state) { this.state = s; this.onState(s); } }

  private loop = async () => {
    if (!this.on) return;
    try {
      const r = await api.voice.poll(this.after);
      for (const e of r.events) {
        this.after = e.id;
        if (e.type === "wake") beep();
        else if (e.type === "command" && e.text) this.onCommand(e.text);
        else if (e.type === "error") this.onNote(e.text || "Voice error");
      }
      this.set(r.state as VState);
      if (r.state === "off" && Date.now() - this.startedAt > 4000) {
        this.on = false;
        this.onNote(r.error || "Voice stopped. Check your microphone, then turn it on again in Settings.");
        return;
      }
    } catch { /* backend busy, try again */ }
    this.timer = window.setTimeout(this.loop, 600);
  };
}
