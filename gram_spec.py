"""Today's TikTok script for the Gram Browser iOS app: App Store facts + real screenshots + a Claude-written script.

Usage: python gram_spec.py <slot> <out_dir>      slot = 0, 1, ... (picks a different theme per slot and day)
Env:   ANTHROPIC_API_KEY. Writes <out_dir>/spec.json, icon.png and shot-N.jpg.
"""
import datetime as dt, json, os, re, sys, urllib.request

APP_ID = "6826197449"
STORE = f"https://apps.apple.com/app/id{APP_ID}"
TODAY = dt.date.today()
# Gram Plus prices change on 2026-12-10 (scheduled in App Store Connect).
MONTH, YEAR = ("5.99", "29.99") if TODAY >= dt.date(2026, 12, 10) else ("2.99", "19.99")

FACTS = """Gram Browser – Private Adblock (iPhone and iPad, iOS 16.4 or later). Free to download.
Optional Gram Plus subscription: $__M__ per month or $__Y__ per year, free trial for new subscribers.
Features (App Store listing):
- Blocks ads, trackers, pop-ups and cookie banners.
- Private tabs keep no history, cache or cookies.
- Downloads and private tabs can be locked with Face ID.
- Saves files (videos, music, documents) to its own file manager; offline player with background playback and playback speed.
- Play on TV with Chromecast or AirPlay.
- Reader view, page translation, QR code scanner.
- Gram Plus extras: background downloads, several downloads at once, ZIP files, Wi-Fi transfer to a computer,
  a country proxy (covers Gram's own browser only), userscripts.
- Languages: English, German, Turkish."""

THEMES = [  # most people install Gram for saving videos, so 6 of 8 themes are about downloads
    "Save a video from a web page in one tap and watch it offline on a flight or the subway.",
    "Pick the quality before saving (720p or audio only) and keep phone storage under control.",
    "Your downloads are private: lock them with Face ID, they stay out of your photo gallery.",
    "Private tabs + private downloads: no history, cache or cookies, and a Face ID lock.",
    "Saved lectures and podcasts: background playback and playback speed in the offline player.",
    "All your saved videos, audio and files in one Downloads tab, sorted by day, ready offline.",
    "Watch saved videos on the TV with Chromecast or AirPlay.",
    "What the free version does vs Gram Plus at $" + MONTH + " a month, honestly.",
]

SCHEMA = """A video spec is JSON: {"title","description","hashtags":[5 strings without #],"scenes":[...]}.
Scene types (5 or 6 scenes; first is save or hook, last is cta). Look: black background, a big two-line UPPERCASE
headline per scene ("title" in white + "accent" in blue, each 1-3 words), like App Store screenshots.
- save: {"type":"save","vo","title","accent","badge"}  animated: a phone shows a video page, a hand taps the big
  download button, the quality sheet (720p / Audio only) opens, the progress bar fills, "Saved · watch offline".
  badge = 2-4 words pill. Prefer "save" as the FIRST scene for download themes (its first frame is the cover).
- library: {"type":"library","vo","title","accent","stickers":[2 short strings, e.g. "Face ID lock","Works offline"]}
  animated Downloads tab (All/Video/Audio/Files, list of saved videos).
- steps: {"type":"steps","vo","title","accent","steps":[3 short strings, max 4 words each]}
- phone: {"type":"phone","vo","title","accent","image":INDEX}  shows App Store screenshot number INDEX (0-based)
- hook: {"type":"hook","vo","kicker","count":{"from":N,"to":N,"prefix":"$" optional,"format":"int" or "price" (price shows cents, e.g. 2.99)},"line"}
- phone: {"type":"phone","vo","kicker","image":INDEX}  shows App Store screenshot number INDEX (0-based)
- tags: {"type":"tags","vo","title","tags":[3-4 short strings]}
- vs: {"type":"vs","vo","kicker","left":{"label","price","note"},"right":{"label","price","note"}} (left price is struck through)
- stat: {"type":"stat","vo","count":{"from":0,"to":N,"format":"int"},"line","chips":[3-5 short strings]}
- cta: {"type":"cta","vo":"Search Gram Browser on the App Store.","title":"Gram Browser","sub":"Free on the App Store"}
"vo" is the spoken line for that scene, plain English, numbers as words, max 22 words. Kickers: 1-3 words."""

RULES = """Write a 20-30 second TikTok for this iPhone app about the THEME. Hook in the first line: a relatable
everyday wish (e.g. "Want to watch that video later, with no signal?"), then show the app solving it. Short punchy
lines, friendly, not salesy. Say "save videos from web pages", never "any/all websites".
Hard rules:
1. Only claim what FACTS says. Every number and price must appear in FACTS (prices exactly as written).
2. Never say the app downloads videos from Instagram, YouTube, TikTok or any other site, never mention those
   brands, and never suggest saving content you don't own. "Your own files" or "files you save" is fine.
3. No absolute promises ("100% private", "never tracked", "unhackable"). Say "blocks ads and trackers".
4. title: max 90 characters, no hashtags. description: 2 short lines: what it does + "Free on the App Store. Optional
   Gram Plus $__M__/month." then "Save only videos you have the right to save. Voiceover is AI-generated."
8. Nothing sexual or suggestive, no adult sites, no hints about what kind of videos people save.
5. hashtags: exactly 5 real, commonly searched tags for this theme (e.g. iphonetips, adblocker, privacy, iosapps).
7. A count (hook or stat "to") must be a price from FACTS, $0 (free to download, prefix "$"), or 3 (app languages).
   Never invent counts like "9 ads blocked" or "0 pop-ups".
6. Use phone scenes with images 0..N-1 only; pick screenshots that plausibly match the line.
Return only the JSON object."""
FACTS = FACTS.replace("__M__", MONTH).replace("__Y__", YEAR)
RULES = RULES.replace("__M__", MONTH)



def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        return r.read()


def store_assets(out):
    data = json.loads(get(f"https://itunes.apple.com/lookup?id={APP_ID}&country=us"))["results"][0]
    open(os.path.join(out, "icon.png"), "wb").write(get(data["artworkUrl512"].replace(".jpg", ".png")))
    shots = []
    for i, u in enumerate((data.get("screenshotUrls") or [])[:8]):
        p = os.path.join(out, f"shot-{i}.jpg")
        open(p, "wb").write(get(u))
        shots.append(p)
    return data, shots



def growth_context(niche, channel_match):
    """Today's trend brief + our own best/worst posts, as extra prompt text."""
    parts = []
    try:
        brief = json.load(open(f"state/trends/{niche}-{TODAY:%Y%m%d}.json"))
        if brief:
            parts.append("TODAY'S TREND BRIEF for this niche (from web research; use its hook styles, first-second rule and "
                         "retention tricks, but every number and claim must still follow the rules above):\n"
                         + json.dumps({k: v for k, v in brief.items() if k != "evidence"}, ensure_ascii=False))
    except Exception:
        pass
    try:
        from stats import notes
        n = notes(channel_match)
        if n:
            parts.append(n)
    except Exception:
        pass
    return ("\n\n" + "\n\n".join(parts)) if parts else ""

def claude(theme, shots, version, fix=""):
    import anthropic, base64
    n_shots = len(shots)
    client = anthropic.Anthropic(timeout=600)
    msg = (f"{SCHEMA}\n\n{RULES}\n\nFACTS:\n{FACTS}\nLatest version: {version}.\n\nTHEME: {theme}\n"
           f"Screenshots available: {n_shots} (indexes 0..{n_shots - 1}), attached below in index order. "
           f"A phone scene's kicker/claim MUST describe what its screenshot actually shows; never pick a "
           f"screenshot about downloading or saving media.{fix}" + growth_context("gram", "gram"))
    content = [{"type": "text", "text": msg}]
    for i, pth in enumerate(shots):
        content += [{"type": "text", "text": f"Screenshot {i}:"},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                 "data": base64.b64encode(open(pth, "rb").read()).decode()}}]
    resp = client.messages.create(model=os.environ.get("SCRIPT_MODEL", "claude-opus-5-5"), max_tokens=16000,
                                  output_config={"effort": "high"}, messages=[{"role": "user", "content": content}])
    text = "".join(b.text for b in resp.content if b.type == "text")
    return json.loads(text[text.find("{"): text.rfind("}") + 1])


BANNED = re.compile(r"instagram|youtube|tik ?tok|facebook|netflix|spotify|100 ?%|unhackable|never track|completely private"
                    r"|any website|from any site|all websites|every site|porn|adult|nsfw|xxx|onlyfans", re.I)


def check(spec, n_shots):
    errs = []
    sc = spec.get("scenes", [])
    if not sc or sc[0].get("type") not in ("hook", "save") or sc[-1].get("type") != "cta":
        errs.append("save or hook first, cta last")
    if not 4 <= len(sc) <= 7:
        errs.append("4-7 scenes")
    text = json.dumps(spec, ensure_ascii=False)
    if BANNED.search(text):
        errs.append("banned word: " + BANNED.search(text).group())
    allowed = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", FACTS)} | {float(i) for i in range(11)}
    for s in sc:
        if s.get("type") not in ("hook", "phone", "tags", "vs", "stat", "cta", "save", "library", "steps"):
            errs.append("bad scene type")
        if s.get("type") == "phone" and not (isinstance(s.get("image"), int) and 0 <= s["image"] < max(n_shots, 1)):
            errs.append("bad image index")
        if len(s.get("vo", "").split()) > 28:
            errs.append("vo too long")
        shown = {k: v for k, v in s.items() if k not in ("vo", "type", "image", "count")}
        if isinstance(s.get("count"), dict):
            shown["to"] = s["count"].get("to")
            ok = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", FACTS)} | {3.0}  # 3 = app languages
            if s["count"].get("prefix") == "$":
                ok.add(0.0)  # $0 = free to download
            try:
                if float(s["count"].get("to")) not in ok:
                    errs.append(f"count {s['count'].get('to')} is not a FACTS number (use a price, $0 free, or 3 languages)")
            except (TypeError, ValueError):
                errs.append("count.to must be a number")
        onscreen = json.dumps(shown)
        for n in re.findall(r"\d+(?:\.\d+)?", onscreen):
            if float(n) not in allowed:
                errs.append(f"number {n} not in facts")
    return errs


def main(slot, out):
    os.makedirs(out, exist_ok=True)
    data, shots = store_assets(out)
    ti = os.environ.get("THEME_INDEX")
    theme = THEMES[int(ti) % len(THEMES) if ti else (TODAY.toordinal() * 2 + int(slot)) % len(THEMES)]
    print("theme:", theme)
    spec, errs = None, []
    for attempt in range(3):
        try:
            cand = claude(theme, shots, data.get("version", ""),
                          f"\n\nYour previous draft was rejected for: {errs}. Fix that." if attempt else "")
            errs = check(cand, len(shots))
        except Exception as e:
            errs = [f"{type(e).__name__}: {e}"]
        if not errs:
            spec = cand
            break
        print(f"attempt {attempt + 1} rejected: {errs[:5]}")
    if spec is None:
        sys.exit("no valid script today")
    spec.update({
        "id": f"gram-{TODAY:%Y%m%d}-{slot}", "brand": "Gram Browser", "accent": "#3B82F6",
        "iconPath": os.path.join(out, "icon.png"), "images": shots,
        "ctaUrl": "Free on the App Store", "link": STORE, "tags": ["iphone", "browser", "adblock", "privacy"],
    })
    base_tags = ["iphonetips", "iosapps"]
    extra = [t.lstrip("#").lower().replace(" ", "") for t in spec.get("hashtags", []) if t.lstrip("#").lower() not in base_tags]
    spec["hashtags"] = base_tags + (extra or ["adblocker", "privacy", "safari"])[:3]
    spec["description"] = spec.get("description", "").strip() + f"\n\n{STORE}"
    if "right to save" not in spec["description"]:
        spec["description"] += "\nSave only videos you have the right to save."
    if "AI-generated" not in spec["description"]:
        spec["description"] += "\nVoiceover is AI-generated."
    json.dump(spec, open(os.path.join(out, "spec.json"), "w"), indent=2, ensure_ascii=False)
    print("wrote", spec["id"], "-", spec["title"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
