"""Voice without the browser: wake word + dictation use Windows' built-in speech recognizer (System.Speech),
spoken replies use Windows SAPI. Nothing to download. If a Groq key exists, commands are re-transcribed with Whisper
for better accuracy (and WhatsApp voice notes can be understood)."""
import base64, json, os, subprocess, threading, time
from collections import deque
import httpx
import core

DIR = core.APP_DIR / "voice"
DIR.mkdir(exist_ok=True)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

LISTENER = r'''
param([string]$FlagDir, [int]$ParentPid)
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
function Emit($o) { [Console]::Out.WriteLine(($o | ConvertTo-Json -Compress)); [Console]::Out.Flush() }
try {
  $rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
  $rec.SetInputToDefaultAudioDevice()
} catch { Emit @{event="error"; message=("No microphone or Windows speech recognizer found: " + $_.Exception.Message)}; exit 1 }
$choices = New-Object System.Speech.Recognition.Choices
foreach ($p in @("hey jarvis","hi jarvis","okay jarvis","ok jarvis","jarvis")) { $choices.Add($p) }
$gb = New-Object System.Speech.Recognition.GrammarBuilder; $gb.Append($choices)
$wake = New-Object System.Speech.Recognition.Grammar($gb); $wake.Name = "wake"
$dict = New-Object System.Speech.Recognition.DictationGrammar
function WakeMode { $rec.UnloadAllGrammars(); $rec.LoadGrammar($wake); $rec.LoadGrammar($dict) }
WakeMode
Emit @{event="ready"}
while ($true) {
  if (Test-Path "$FlagDir\stop.flag") { break }
  if (-not (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)) { break }
  if (Test-Path "$FlagDir\mute.flag") { Start-Sleep -Milliseconds 300; continue }
  $ptt = Test-Path "$FlagDir\ptt.flag"
  if ($ptt) { Remove-Item "$FlagDir\ptt.flag" -Force -ErrorAction SilentlyContinue }
  if (-not $ptt) {
    $r = $rec.Recognize([TimeSpan]::FromSeconds(2))
    if ($r -eq $null) { continue }
    if ($r.Grammar.Name -eq "wake") {
      if ($r.Confidence -lt 0.5) { continue }
      Emit @{event="wake"}
    } else {
      $t = [string]$r.Text
      if ($t -match '^(?:hey|hay|hi|ok|okay)\s+(?:jarvis|jarvas|travis|service|gervais|jarvi)\s+(.+)$') {
        Emit @{event="speech"; text=$matches[1]; wav=""; inline=$true}
      }
      continue
    }
  }
  $rec.UnloadAllGrammars(); $rec.LoadGrammar($dict)
  $rec.EndSilenceTimeout = [TimeSpan]::FromSeconds(1.2)
  Emit @{event="listening"}
  $c = $rec.Recognize([TimeSpan]::FromSeconds(8))
  WakeMode
  if ($c -ne $null -and $c.Text) {
    $wav = ""
    try { $ms = New-Object System.IO.MemoryStream; $c.Audio.WriteToWaveStream($ms); $wav = [Convert]::ToBase64String($ms.ToArray()) } catch {}
    Emit @{event="speech"; text=[string]$c.Text; wav=$wav}
  } else { Emit @{event="nospeech"} }
}
'''

SAY = r'''
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $s.GetInstalledVoices() | Where-Object { $_.Enabled }
foreach ($p in @("George","Ravi","David","Mark","James","Richard")) {
  $v = $voices | Where-Object { $_.VoiceInfo.Name -like "*$p*" } | Select-Object -First 1
  if ($v) { $s.SelectVoice($v.VoiceInfo.Name); break }
}
$s.Rate = 1
$s.Speak($env:JARVIS_SAY)
'''


def groq_transcribe(data: bytes, filename="speech.wav", mime="audio/wav"):
    key = core.get_key("groq")
    if not key:
        return None
    try:
        r = httpx.post("https://api.groq.com/openai/v1/audio/transcriptions", headers={"Authorization": f"Bearer {key}"},
                       files={"file": (filename, data, mime)}, data={"model": "whisper-large-v3-turbo", "temperature": "0"}, timeout=60)
        if r.status_code < 400:
            return (r.json().get("text") or "").strip() or None
    except Exception:
        pass
    return None


class Voice:
    def __init__(self):
        self.proc = None
        self.say_proc = None
        self.events = deque(maxlen=300)
        self.n = 0
        self.state = "off"
        self.error = ""

    def _push(self, type_, **kw):
        self.n += 1
        self.events.append({"id": self.n, "type": type_, **kw})

    def start(self):
        if os.name != "nt":
            raise RuntimeError("Voice control needs Windows.")
        if self.proc and self.proc.poll() is None:
            return
        for f in ("stop.flag", "ptt.flag", "mute.flag"):
            (DIR / f).unlink(missing_ok=True)
        ps = DIR / "listener.ps1"
        ps.write_text(LISTENER, encoding="utf-8")
        self.proc = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps), str(DIR), str(os.getpid())],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=NO_WINDOW)
        self.error, self.state = "", "starting"
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def stop(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            (DIR / "stop.flag").touch()
            try: p.kill()
            except Exception: pass
        self.state = "off"

    def ptt(self):
        if not (self.proc and self.proc.poll() is None):
            self.start()
        (DIR / "ptt.flag").touch()

    def _read(self, proc):
        for line in proc.stdout:
            try:
                e = json.loads(line)
            except Exception:
                continue
            ev = e.get("event")
            if ev == "ready": self.state = "wake"
            elif ev == "wake": self._push("wake"); self.state = "listening"
            elif ev == "listening": self.state = "listening"
            elif ev == "speech":
                self.state = "thinking"
                text = (e.get("text") or "").strip()
                if e.get("wav") and not e.get("inline"):
                    better = groq_transcribe(base64.b64decode(e["wav"]))
                    text = better or text
                if text: self._push("command", text=text)
                self.state = "wake"
            elif ev == "nospeech": self._push("nospeech"); self.state = "wake"
            elif ev == "error":
                self.error = e.get("message", "Voice error")
                self._push("error", text=self.error)
                self.state = "off"
        if proc is self.proc:
            self.state = "off"

    def speak(self, text):
        self.stop_speaking()
        import re
        clean = re.sub(r"```.*?```", " ", text, flags=re.S)
        clean = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", clean)
        clean = re.sub(r"https?://\S+", "link", clean)
        clean = re.sub(r"[*_`#>|]", " ", clean).strip()[:700]
        if not clean or os.name != "nt":
            return
        (DIR / "say.ps1").write_text(SAY, encoding="utf-8")
        (DIR / "mute.flag").touch()
        p = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(DIR / "say.ps1")],
                             env={**os.environ, "JARVIS_SAY": clean}, creationflags=NO_WINDOW)
        self.say_proc = p
        threading.Thread(target=self._wait_say, args=(p,), daemon=True).start()

    def _wait_say(self, p):
        p.wait()
        if p is self.say_proc:
            self.say_proc = None
            (DIR / "mute.flag").unlink(missing_ok=True)

    def stop_speaking(self):
        p, self.say_proc = self.say_proc, None
        if p and p.poll() is None:
            try: p.kill()
            except Exception: pass
        (DIR / "mute.flag").unlink(missing_ok=True)

    def poll(self, after):
        st = self.state
        if self.say_proc and self.say_proc.poll() is None:
            st = "speaking"
        elif self.proc is not None and self.proc.poll() is not None:
            st = "off"
        return {"state": st, "error": self.error, "events": [e for e in self.events if e["id"] > after]}


VOICE = Voice()
