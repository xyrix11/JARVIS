"""Thin REST clients for OpenAI, Anthropic and Google Gemini (no SDKs needed)."""
import base64, re
import httpx
import core


_C = None


def _client():
    global _C
    if _C is None or _C.is_closed:
        _C = httpx.AsyncClient(timeout=180)
    return _C


class _Keep:
    """Reuse one HTTPS connection across calls (saves a handshake on every model request)."""
    async def __aenter__(self): return _client()
    async def __aexit__(self, *a): return False


class ProviderError(Exception):
    pass


# Providers that speak the OpenAI chat format
COMPAT = {"openai": "https://api.openai.com/v1", "groq": "https://api.groq.com/openai/v1",
          "openrouter": "https://openrouter.ai/api/v1", "mistral": "https://api.mistral.ai/v1"}


PREFER = {"groq": ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
          "openrouter": ["openrouter/free"], "mistral": ["mistral-small-latest", "mistral-large-latest"],
          "openai": ["gpt-4o", "gpt-4o-mini"]}
SKIP = re.compile(r"whisper|guard|orpheus|tts|embed|moderation|safeguard|rerank|image|dall|transcribe|audio", re.I)


async def _working_model(h, provider, key):
    """Ask the provider which models exist right now and pick a sensible one."""
    if provider == "openrouter":
        return "openrouter/free"
    try:
        r = await h.get(COMPAT[provider] + "/models", headers={"Authorization": f"Bearer {key}"})
        ids = [m["id"] for m in r.json().get("data", [])]
    except Exception:
        return None
    for p in PREFER.get(provider, []):
        if p in ids:
            return p
    usable = [i for i in ids if not SKIP.search(i)]
    return usable[0] if usable else None


VISION_DEFAULT = {"openai": "gpt-4o", "groq": "meta-llama/llama-4-scout-17b-16e-instruct", "mistral": "mistral-small-latest", "openrouter": "openrouter/free"}
VISION_HINT = re.compile(r"llama-4|vision|pixtral|llava|scout|maverick|gemma-3|qwen.*vl|gpt-4o|gemini|claude|mistral-small", re.I)


def _vmodel(provider):
    s = core.get_settings()
    return s.get("vision_models", {}).get(provider) or VISION_DEFAULT.get(provider) or s["models"][provider]


async def _pick_vision(h, provider, key):
    if provider == "openrouter": return "openrouter/free"
    try:
        r = await h.get(COMPAT[provider] + "/models", headers={"Authorization": f"Bearer {key}"})
        ids = [m["id"] for m in r.json().get("data", [])]
    except Exception:
        return None
    ok = [i for i in ids if VISION_HINT.search(i) and not SKIP.search(i)]
    for pref in ("llama-4-scout", "llama-4-maverick", "gpt-4o"):
        for i in ok:
            if pref in i: return i
    return ok[0] if ok else None


async def see(provider, prompt, jpeg, system="", max_tokens=900):
    """Ask a vision-capable model about an image (a screenshot)."""
    key = core.get_key(provider)
    if not key:
        raise ProviderError(f"{core.PROVIDERS[provider]} is not connected.")
    b64, model = base64.b64encode(jpeg).decode(), _vmodel(provider)
    async with _Keep() as h:
        try:
            if provider in COMPAT:
                def post(mdl):
                    return h.post(f"{COMPAT[provider]}/chat/completions", headers={"Authorization": f"Bearer {key}"},
                                  json={"model": mdl, "messages": [{"role": "system", "content": system}, {"role": "user", "content": [
                                      {"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}}]}]})
                r = await post(model)
                if r.status_code in (400, 404) and "model" in r.text.lower():
                    new = await _pick_vision(h, provider, key)
                    if new and new != model:
                        core.save_settings({"vision_models": {provider: new}})
                        r = await post(new)
                return _ok(r)["choices"][0]["message"]["content"] or ""
            if provider == "anthropic":
                r = await h.post("https://api.anthropic.com/v1/messages", headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                                 json={"model": model, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": [
                                     {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}, {"type": "text", "text": prompt}]}]})
                return "".join(b.get("text", "") for b in _ok(r)["content"])
            r = await h.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", headers={"x-goog-api-key": key},
                             json={"systemInstruction": {"parts": [{"text": system}]},
                                   "contents": [{"role": "user", "parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": b64}}]}]})
            return "".join(x.get("text", "") for x in _ok(r)["candidates"][0]["content"]["parts"])
        except httpx.HTTPError as e:
            raise ProviderError(f"Network error talking to {core.PROVIDERS[provider]}: {e}")


def connected():
    return [p for p in core.PROVIDERS if core.get_key(p)]


def _norm(messages):
    out = []
    for m in messages:
        if out and out[-1]["role"] == m["role"]:
            out[-1]["content"] += "\n\n" + m["content"]
        else:
            out.append({"role": m["role"], "content": m["content"]})
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def _ok(r):
    if r.status_code >= 400:
        raise ProviderError(f"API error {r.status_code}: {r.text[:300]}")
    return r.json()


async def chat(provider, messages, system="", model=None, max_tokens=4096):
    key = core.get_key(provider)
    if not key:
        raise ProviderError(f"{core.PROVIDERS[provider]} is not connected.")
    model = model or core.get_settings()["models"][provider]
    msgs = _norm(messages)
    async with _Keep() as h:
        try:
            if provider in COMPAT:
                def _post(mdl):
                    return h.post(f"{COMPAT[provider]}/chat/completions", headers={"Authorization": f"Bearer {key}"},
                                  json={"model": mdl, "messages": [{"role": "system", "content": system}] + msgs})
                r = await _post(model)
                if r.status_code in (400, 404) and "model" in r.text.lower():  # outdated model name: self-heal once
                    new = await _working_model(h, provider, key)
                    if new and new != model:
                        core.save_settings({"models": {provider: new}})
                        r = await _post(new)
                return _ok(r)["choices"][0]["message"]["content"] or ""
            if provider == "anthropic":
                r = await h.post("https://api.anthropic.com/v1/messages",
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                                 json={"model": model, "max_tokens": max_tokens, "system": system, "messages": msgs})
                return "".join(b.get("text", "") for b in _ok(r)["content"])
            r = await h.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                             headers={"x-goog-api-key": key},
                             json={"systemInstruction": {"parts": [{"text": system}]},
                                   "contents": [{"role": "user" if m["role"] == "user" else "model",
                                                 "parts": [{"text": m["content"]}]} for m in msgs]})
            parts = _ok(r)["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except httpx.HTTPError as e:
            raise ProviderError(f"Network error talking to {core.PROVIDERS[provider]}: {e}")


async def test(provider):
    if provider in COMPAT:  # validate the key itself, so a wrong model name can't cause a false "rejected"
        path = "/key" if provider == "openrouter" else "/models"
        try:
            async with httpx.AsyncClient(timeout=30) as h:
                r = await h.get(COMPAT[provider] + path, headers={"Authorization": f"Bearer {core.get_key(provider)}"})
            if r.status_code >= 400:
                return False, f"API error {r.status_code}: {r.text[:300]}"
            return True, ""
        except httpx.HTTPError as e:
            return False, f"Network error: {e}"
    try:
        await chat(provider, [{"role": "user", "content": "Reply with the single word OK."}], max_tokens=16)
        return True, ""
    except ProviderError as e:
        return False, str(e)
