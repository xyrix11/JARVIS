"""Thin REST clients for OpenAI, Anthropic and Google Gemini (no SDKs needed)."""
import httpx
import core


class ProviderError(Exception):
    pass


# Providers that speak the OpenAI chat format
COMPAT = {"openai": "https://api.openai.com/v1", "groq": "https://api.groq.com/openai/v1",
          "openrouter": "https://openrouter.ai/api/v1", "mistral": "https://api.mistral.ai/v1"}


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
    async with httpx.AsyncClient(timeout=180) as h:
        try:
            if provider in COMPAT:
                r = await h.post(f"{COMPAT[provider]}/chat/completions",
                                 headers={"Authorization": f"Bearer {key}"},
                                 json={"model": model, "messages": [{"role": "system", "content": system}] + msgs})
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
