"""3D lessons: the AI writes a lesson plus a small 3D scene description (JSON) that the app draws with three.js.
The scene is data, never code, so it cannot run anything."""
import json, re, time
import core, providers

SYSTEM = """You are a brilliant, friendly teacher. Teach the topic with a short lesson AND a 3D scene that shows it visually.
Return ONLY one JSON object, no code fences:
{"title": str, "summary": str (two sentences),
 "steps": [{"heading": str, "text": str}] (3 to 6 short steps),
 "scene": {"objects": [...], "links": [[id, id, ...]]},
 "quiz": [{"q": str, "options": [3 or 4 strings], "answer": index of the correct option}] (exactly 3)}
Each object: {"id": str, "shape": "sphere"|"box"|"cylinder"|"cone"|"torus", "size": number or [x,y,z] (0.2 to 4),
 "color": "#rrggbb", "position": [x,y,z] (each between -8 and 8), "label": str (optional), "glow": true (optional),
 "opacity": 0 to 1 (optional), "spin": number (optional), "orbit": {"around": other object id, "radius": number, "speed": number} (optional, the other object must be listed earlier)}.
links draw lines between objects in order (bonds, connections, flows). Use 6 to 30 objects so the scene explains the topic:
solar system = sun plus orbiting planets; water molecule = oxygen sphere with two hydrogen spheres linked; cell = nucleus and organelles;
linked list = boxes linked in a row; atom = nucleus with orbiting electrons. Make it accurate, clear and visually appealing."""

SHAPES = {"sphere", "box", "cylinder", "cone", "torus"}


def _num(v, lo, hi, default):
    try: return max(lo, min(hi, float(v)))
    except Exception: return default


def clean(d):
    if not isinstance(d, dict): raise ValueError("not an object")
    objs, seen = [], set()
    for o in (d.get("scene", {}).get("objects") or [])[:60]:
        if not isinstance(o, dict) or not o.get("id") or o["id"] in seen: continue
        size = o.get("size", 1)
        size = [_num(x, 0.05, 6, 1) for x in size[:3]] if isinstance(size, list) and len(size) == 3 else _num(size, 0.05, 6, 1)
        pos = o.get("position") or [0, 0, 0]
        pos = [_num(x, -20, 20, 0) for x in (list(pos) + [0, 0, 0])[:3]]
        item = {"id": str(o["id"]), "shape": o.get("shape") if o.get("shape") in SHAPES else "sphere", "size": size,
                "color": o["color"] if re.fullmatch(r"#[0-9a-fA-F]{6}", str(o.get("color", ""))) else "#4aa8ff", "position": pos}
        if o.get("label"): item["label"] = str(o["label"])[:32]
        if o.get("glow"): item["glow"] = True
        if o.get("opacity") is not None: item["opacity"] = _num(o["opacity"], 0.05, 1, 1)
        if o.get("spin") is not None: item["spin"] = _num(o["spin"], -5, 5, 0)
        orb = o.get("orbit")
        if isinstance(orb, dict) and orb.get("around") in seen:
            item["orbit"] = {"around": orb["around"], "radius": _num(orb.get("radius"), 0.3, 18, 3), "speed": _num(orb.get("speed"), -4, 4, 0.5)}
        seen.add(item["id"]); objs.append(item)
    links = [[i for i in l if i in seen] for l in (d.get("scene", {}).get("links") or []) if isinstance(l, list)]
    quiz = []
    for q in (d.get("quiz") or [])[:5]:
        opts = [str(x)[:120] for x in (q.get("options") or [])][:5]
        if q.get("q") and len(opts) >= 2:
            quiz.append({"q": str(q["q"])[:200], "options": opts, "answer": int(_num(q.get("answer"), 0, len(opts) - 1, 0))})
    steps = [{"heading": str(s.get("heading", ""))[:80], "text": str(s.get("text", ""))[:600]} for s in (d.get("steps") or [])[:8] if isinstance(s, dict)]
    if not objs and not steps: raise ValueError("empty lesson")
    return {"title": str(d.get("title", "Lesson"))[:100], "summary": str(d.get("summary", ""))[:500], "steps": steps,
            "scene": {"objects": objs, "links": [l for l in links if len(l) >= 2]}, "quiz": quiz}


def extract(raw):
    m = re.search(r"\{.*\}", raw, re.S)
    if not m: raise ValueError("no JSON")
    return json.loads(m.group(0), strict=False)


async def make_lesson(topic: str, level: str):
    conn = providers.connected()
    if not conn: raise providers.ProviderError("Connect an AI model first (AI Models page).")
    s = core.get_settings()
    primary = s["primary"] if s["primary"] in conn else conn[0]
    msgs = [{"role": "user", "content": f"Topic: {topic}\nStudent level: {level}"}]
    last = None
    for attempt in range(2):
        raw = await providers.chat(primary, msgs, SYSTEM, max_tokens=4000)
        try:
            lesson = clean(extract(raw))
            break
        except Exception as e:  # noqa
            last = e
            msgs = msgs + [{"role": "assistant", "content": raw}, {"role": "user", "content": "That was not valid JSON for the schema. Reply with ONLY the corrected JSON object."}]
    else:
        raise providers.ProviderError(f"The AI did not return a usable lesson ({last}). Try again, or pick a stronger model as the brain.")
    lid = core.q("insert into lessons(topic,data,created) values(?,?,?) returning id", (topic, json.dumps(lesson), time.time()), one=True)
    lesson["id"] = lid["id"] if lid else 0
    return lesson
