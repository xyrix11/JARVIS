"""Instant commands: simple requests are recognised and run immediately, with no AI call (about 100x faster)."""
import re
from datetime import datetime

URL_SITES = {"youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
             "chatgpt": "https://chatgpt.com", "chat gpt": "https://chatgpt.com", "instagram": "https://www.instagram.com",
             "facebook": "https://www.facebook.com", "twitter": "https://x.com", "x": "https://x.com", "github": "https://github.com",
             "netflix": "https://www.netflix.com", "linkedin": "https://www.linkedin.com", "reddit": "https://www.reddit.com",
             "amazon": "https://www.amazon.in", "maps": "https://maps.google.com", "google maps": "https://maps.google.com",
             "claude": "https://claude.ai", "gemini": "https://gemini.google.com", "pinterest": "https://www.pinterest.com"}
APP_OR_SITE = {"whatsapp": "https://web.whatsapp.com", "telegram": "https://web.telegram.org", "spotify": "https://open.spotify.com",
               "discord": "https://discord.com/app"}
DEVICE = r"(?:\s+(?:my|the))?(?:\s+(?:laptop|pc|computer|system|machine))?"


def _step(tool, args, fallback=None):
    return {"tool": tool, "args": args, **({"fallback": fallback} if fallback else {})}


def match(message: str):
    t = message.strip().lower().rstrip(".!?")
    t = re.sub(r"^(?:hey |ok |okay )?jarvis[,!]?\s*", "", t)
    t = re.sub(r"^(?:please|can you|could you|would you|kindly)\s+", "", t)
    t = re.sub(r"\s+(?:please|for me|now)$", "", t).strip()
    if not t or len(t) > 70 or re.search(r"\b(?:and|then|after|also)\b|,", t):
        return None

    m = re.fullmatch(r"(?:open|launch|start|run|go to)\s+(?:the\s+)?(.+)", t)
    if m:
        target = m.group(1).strip()
        if re.search(r"\b(?:folder|file|files|document|photo|picture|video|my|chat|new|tab|window)\b", target):
            return None
        if target in URL_SITES:
            return {"steps": [_step("open_url", {"url": URL_SITES[target]})], "say": f"Opening {target.title()}."}
        if target in APP_OR_SITE:
            return {"steps": [_step("open_app", {"name": target}, _step("open_url", {"url": APP_OR_SITE[target]}))], "say": f"Opening {target.title()}."}
        if re.fullmatch(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?", target):
            return {"steps": [_step("open_url", {"url": "https://" + target})], "say": f"Opening {target}."}
        return {"steps": [_step("open_app", {"name": target})], "say": f"Opening {target.title()}."}

    P = lambda pat: re.fullmatch(pat, t)
    if P(r"lock" + DEVICE + r"(?:\s+screen)?"): return {"steps": [_step("power", {"action": "lock"})], "say": "Locking."}
    if P(r"(?:go to |put" + DEVICE + r" to )?sleep" + DEVICE): return {"steps": [_step("power", {"action": "sleep"})], "say": "Going to sleep."}
    if P(r"shut ?down" + DEVICE) or P(r"turn off" + DEVICE): return {"steps": [_step("power", {"action": "shutdown"})], "say": "Shutting down in 20 seconds. Say cancel shutdown to stop it."}
    if P(r"(?:restart|reboot)" + DEVICE): return {"steps": [_step("power", {"action": "restart"})], "say": "Restarting in 20 seconds. Say cancel restart to stop it."}
    if P(r"cancel(?: the)?\s*(?:shut ?down|restart|reboot)"): return {"steps": [_step("power", {"action": "cancel"})], "say": "Cancelled."}
    if P(r"(?:turn )?(?:the )?volume up|louder|increase (?:the )?volume|raise (?:the )?volume"): return {"steps": [_step("volume", {"action": "up", "steps": 6})], "say": "Louder."}
    if P(r"(?:turn )?(?:the )?volume down|quieter|lower (?:the )?volume|decrease (?:the )?volume|reduce (?:the )?volume"): return {"steps": [_step("volume", {"action": "down", "steps": 6})], "say": "Quieter."}
    if P(r"mute|unmute|toggle mute"): return {"steps": [_step("volume", {"action": "mute"})], "say": "Done."}
    if P(r"pause|play|resume|pause (?:the )?(?:music|video|song)|play (?:the )?(?:music|video|song)|play/pause"): return {"steps": [_step("media", {"action": "play_pause"})], "say": "Done."}
    if P(r"next(?: song| track| video)?|skip(?: this)?(?: song| track)?"): return {"steps": [_step("media", {"action": "next"})], "say": "Next."}
    if P(r"previous(?: song| track)?|go back(?: a song)?"): return {"steps": [_step("media", {"action": "previous"})], "say": "Previous."}
    if P(r"(?:take (?:a )?)?screenshot|capture (?:the |my )?screen|/screen"): return {"steps": [_step("screenshot", {})], "say": "Here's your screenshot."}
    m = P(r"close (?:the )?([\w .-]{2,30})")
    if m and not re.search(r"\b(?:tab|window|file|door)\b", m.group(1)): return {"steps": [_step("close_app", {"name": m.group(1).strip()})], "say": f"Closing {m.group(1).strip()}."}
    if P(r"what(?:'s| is) the time|what time is it|time|tell me the time|current time"): return {"say": "It's " + datetime.now().strftime("%I:%M %p").lstrip("0") + "."}
    if P(r"what(?:'s| is)(?: the)?(?: today's)? date|what day is it|today's date|date"): return {"say": "Today is " + datetime.now().strftime("%A, %d %B %Y") + "."}
    return None
