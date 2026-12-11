"""Write today's video spec for one actor: fresh data from the actor on Apify + a new script from Claude.

Usage: python gen_spec.py <actor> <out.json>     actor = formd | pagespeed | jobs | cws | reviews | rank
Env:   ANTHROPIC_API_KEY (required for a new script), APIFY_TOKEN (fresh data; without it only the base facts are used)
Falls back to specs/<base>.json only if that base video was never published (state/published.json).
"""
import datetime as dt, json, os, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TODAY = dt.date.today()
DAY = TODAY.toordinal()


def rot(items, n=1, salt=0):
    k = (DAY + salt) % len(items)
    return [items[(k + i) % len(items)] for i in range(n)]


SITES = ["https://www.bbc.com/", "https://www.cnn.com/", "https://www.nytimes.com/", "https://www.walmart.com/",
         "https://www.target.com/", "https://www.homedepot.com/", "https://www.ebay.com/", "https://www.etsy.com/",
         "https://www.zillow.com/", "https://www.yelp.com/", "https://www.tripadvisor.com/", "https://www.weather.com/",
         "https://www.espn.com/", "https://www.foxnews.com/", "https://www.usatoday.com/", "https://www.forbes.com/",
         "https://www.bestbuy.com/", "https://www.macys.com/", "https://www.lowes.com/", "https://www.costco.com/"]
COMPANIES = ["figma", "stripe", "airbnb", "notion", "discord", "duolingo", "reddit", "coinbase", "dropbox",
             "pinterest", "databricks", "plaid", "ramp", "anduril", "gusto", "asana", "robinhood", "brex"]
CWS_KW = ["email finder", "seo", "screenshot", "grammar", "password manager", "ad blocker", "translate",
          "pdf", "productivity", "color picker", "tab manager", "linkedin", "shopping", "vpn", "ai writer"]
APPS = ["com.duolingo", "com.spotify.music", "com.calm.android", "com.headspace.android", "com.strava",
        "com.myfitnesspal.android", "com.ubercab", "com.airbnb.android", "com.zhiliaoapp.musically", "com.pinterest",
        "com.instagram.android", "com.whatsapp", "com.snapchat.android", "com.netflix.mediaclient", "com.canva.editor"]
RANK = [("meditation", "com.calm.android"), ("music", "com.spotify.music"), ("language learning", "com.duolingo"),
        ("running", "com.strava"), ("calorie counter", "com.myfitnesspal.android"), ("photo editor", "com.canva.editor"),
        ("budget", "com.mint"), ("habit tracker", "com.habitify"), ("vpn", "com.nordvpn.android"),
        ("notes", "com.evernote"), ("podcast", "com.spotify.music"), ("fitness", "com.nike.ntc")]

ACTORS = {
    "formd": ("sec-form-d-funding-leads-scraper", "formd-01",
              lambda: {"daysBack": 3, "excludeFunds": True, "maxResults": 60}),
    "pagespeed": ("pagespeed-core-web-vitals-monitor", "pagespeed-01",
                  lambda: {"urls": rot(SITES, 5), "strategy": "mobile", "compareWithPreviousRun": False,
                          "timeoutSecs": 70, "maxConcurrency": 5}),
    "jobs": ("career-site-jobs-scraper", "jobs-01",
             lambda: {"companies": rot(COMPANIES, 2), "maxJobsPerCompany": 400, "onlyNew": False}),
    "cws": ("chrome-web-store-developer-leads-scraper", "cws-01",
            lambda: {"keywords": rot(CWS_KW, 1), "maxResults": 30, "onlyWithEmail": True, "minUsers": 10000}),
    "reviews": ("app-store-google-play-review-monitor", "reviews-01",
                lambda: {"androidApps": rot(APPS, 1), "countries": ["us", "gb"], "firstRunDays": 3,
                         "maxReviewsPerApp": 200, "onlyNew": False}),
    "rank": ("app-store-play-keyword-rank-tracker", "rank-01",
             lambda: (lambda k, a: {"keywords": [k], "androidPackages": [a], "countries": ["us", "gb", "de"],
                                    "stores": ["android"], "competitorsToShow": 5})(*rot(RANK, 1)[0])),
}

DROP = {"description", "text", "body", "content", "reviewText", "replyText", "html", "auditDetails", "audits",
        "screenshots", "#debug", "raw"}


def slim(x, depth=0):
    if isinstance(x, dict):
        return {k: slim(v, depth + 1) for k, v in x.items() if k not in DROP and v not in (None, "", [], {})}
    if isinstance(x, list):
        return [slim(v, depth + 1) for v in x[:10]]
    if isinstance(x, str):
        return x[:160]
    return x


def fresh_data(actor):
    tok = os.environ.get("APIFY_TOKEN")
    if not tok:
        return None
    slug, _, mk = ACTORS[actor]
    inp = mk()
    url = (f"https://api.apify.com/v2/acts/omarbbv~{slug}/run-sync-get-dataset-items"
           f"?timeout=240&memory=1024&clean=true&limit=500")
    req = urllib.request.Request(url, data=json.dumps(inp).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            items = json.loads(r.read().decode())
    except Exception as e:
        body = e.read().decode(errors="replace")[:500] if hasattr(e, "read") else ""
        print(f"apify run failed: {e} {body}", file=sys.stderr)
        return None
    items = [i for i in items if not i.get("error")]
    if not items:
        return None
    return {"input": inp, "itemCount": len(items), "date": TODAY.isoformat(), "items": [slim(i) for i in items[:25]]}


SCHEMA = """A video spec is JSON: {"id","actor","actorUrl","ctaUrl","icon","accent","title","description","tags":[...],
"hashtags":[5 strings without #],"scenes":[...]}. Scene types (pick 5 or 6 scenes, first is hook, last is cta). Big numbers: use format "money" (shows 11M, $6.9M, $22K) when the number has more than 6 digits:
- hook: {"type":"hook","vo","kicker","count":{"from":0,"to":NUMBER,"prefix":"$" optional,"format":"int"|"money"},"line"}
- vs: {"type":"vs","vo","kicker","left":{"label","price","note"},"right":{"label","price","note"}}  (left price is drawn struck-through: use it only for an expensive alternative vs a cheaper/free one)
- cards: {"type":"cards","vo","cards":[3 x {"name","amount","meta","extra"}]}
- stat: {"type":"stat","vo","count":{"from":0,"to":NUMBER,"format":"int"},"line","chips":[3-5 short strings]}
- tags: {"type":"tags","vo","title","tags":[3-5 short strings]}
- cta: copy the base spec's cta scene exactly.
"vo" is the voiceover line for that scene: plain spoken English, numbers written as words, max 24 words.
Captions are built from vo, on-screen text must agree with vo."""

RULES = """Write a NEW short vertical video (25-35 seconds) for today, in the same style and structure as BASE, but with a
different hook angle and wording than BASE, built around TODAY_DATA when it is present.
Audience: people looking for ways to make money online (side hustles, freelancing). The actor is the tool.
Hard rules:
1. Every number, name, price and claim must come from BASE or TODAY_DATA. Never invent numbers or company names.
   Price facts (competitor prices, fees, Fiverr/Upwork ranges) may only be used exactly as BASE states them.
2. No income guarantees, no "get rich", no fake urgency. Say what people can sell and to whom.
3. Keep id format "<actor>-<YYYYMMDD>", keep actor, actorUrl, ctaUrl, icon, accent from BASE.
4. title: hook sentence, max 90 characters, ending with " #shorts". Use a concrete dollar figure or number when BASE/TODAY_DATA has one.
5. description: 3 short paragraphs like BASE: the idea, "Try it: https://<actorUrl>", then a data line naming today's
   date and the source, the price source lines from BASE, and BASE's disclosures ("No income guarantee..." and
   "Voiceover is AI-generated (text-to-speech).") word for word. No hashtags inside description.
6. hashtags: exactly 5: "sidehustle", "makemoneyonline", then 3 niche tags that real people search for this topic.
7. REALISTIC NUMBERS ONLY (owner's firm rule): use modest, believable figures a beginner can relate to:
   prices, fees, per-gig rates, counts from one run. Never millions, never totals like "$10M raised", never
   follower/user counts in the millions, never income projections ("make $5,000/month"). The hook number must be
   a price, a fee, a percentage or a small count (under 10,000).
8. Do not mention personal names of private individuals from the data (founders, reviewers). Company/app names are fine.
Return only the JSON object."""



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

def claude(base, data):
    import anthropic
    client = anthropic.Anthropic(timeout=600)
    msg = (f"{SCHEMA}\n\n{RULES}\n\nTODAY: {TODAY.isoformat()}\n\nBASE:\n{json.dumps(base, ensure_ascii=False)}\n\n"
           f"TODAY_DATA:\n{json.dumps(data, ensure_ascii=False) if data else 'none (use BASE facts only, new angle)'}"
           + growth_context("sidehustle", "side"))
    resp = client.messages.create(model=os.environ.get("SCRIPT_MODEL", "claude-opus-5-5"), max_tokens=16000,
                                  output_config={"effort": "high"},
                                  messages=[{"role": "user", "content": msg}])
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    return json.loads(text[text.find("{"): text.rfind("}") + 1])


NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def nums(s):
    out = []
    for m in NUM.finditer(s):
        try:
            out.append(float(m.group().replace(",", "")))
        except ValueError:
            pass
    return out


def onscreen(spec):
    """Number strings that appear on screen (not the voiceover)."""
    parts = []
    for sc in spec["scenes"]:
        for k, v in sc.items():
            if k in ("vo", "type"):
                continue
            parts.append(json.dumps(v, ensure_ascii=False))
    return " ".join(parts)


def check(spec, base, data):
    errs = []
    if spec["scenes"][0]["type"] != "hook" or spec["scenes"][-1]["type"] != "cta":
        errs.append("first scene must be hook and last cta")
    if not 4 <= len(spec["scenes"]) <= 7:
        errs.append("4-7 scenes")
    for sc in spec["scenes"]:
        if sc["type"] not in ("hook", "vs", "cards", "stat", "tags", "cta", "doc"):
            errs.append("unknown scene " + sc["type"])
        if len(sc.get("vo", "").split()) > 30:
            errs.append("vo too long")
        if "count" in sc and not isinstance(sc["count"].get("to"), (int, float)):
            errs.append("count.to must be a number")
    hook = spec["scenes"][0].get("count", {})
    if isinstance(hook.get("to"), (int, float)) and hook["to"] >= 10000:
        errs.append("hook number too big (realistic numbers only)")
    screen = onscreen(spec) + " " + spec.get("title", "")
    if re.search(r"\d\s*(M|B|million|billion)\b", screen, re.I):
        errs.append("no millions/billions on screen or in title")
    for sc in spec["scenes"]:
        c = sc.get("count", {})
        if isinstance(c.get("to"), (int, float)) and c["to"] >= 100000:
            errs.append("count too big")
    allowed = nums(json.dumps(base, ensure_ascii=False) + json.dumps(data or {}, ensure_ascii=False) + TODAY.isoformat())
    allowed_k = allowed + [a / 1e3 for a in allowed] + [a / 1e6 for a in allowed] + [a * 100 for a in allowed]
    for n in nums(onscreen(spec)):
        if n <= 10:
            continue
        if not any(abs(n - a) <= max(0.06 * a, 0.5) for a in allowed_k if a > 0):
            errs.append(f"number {n} not found in data")
    for k in ("actorUrl", "icon", "accent"):
        spec[k] = base[k]
    spec["ctaUrl"] = base.get("ctaUrl", "Link in description")
    spec["scenes"][-1] = base["scenes"][-1]
    if "Voiceover is AI-generated" not in spec.get("description", ""):
        spec["description"] = spec.get("description", "") + "\n\nNo income guarantee: results depend on your offer and outreach. Voiceover is AI-generated (text-to-speech)."
    if not spec.get("title", "").endswith("#shorts"):
        spec["title"] = spec.get("title", "").strip() + " #shorts"
    return errs


def main(actor, out):
    _, base_id, _ = ACTORS[actor]
    base = json.load(open(os.path.join(HERE, "specs", base_id + ".json")))
    state_p = os.path.join(HERE, "state", "published.json")
    published = json.load(open(state_p)) if os.path.exists(state_p) else []
    spec = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        data = fresh_data(actor)
        print(f"{actor}: fresh data {'yes, ' + str(data['itemCount']) + ' items' if data else 'no'}")
        for attempt in range(2):
            try:
                cand = claude(base, data)
                errs = check(cand, base, data)
            except Exception as e:
                errs = [f"{type(e).__name__}: {e}"]
            if not errs:
                spec = cand
                break
            print(f"{actor}: attempt {attempt + 1} rejected: {errs[:5]}")
    if spec is None:
        if base_id in published:
            sys.exit(f"{actor}: no new script and base already published; skipping today")
        spec = base
    spec["id"] = spec.get("id") or f"{actor}-{TODAY:%Y%m%d}"
    if spec is not base:
        spec["id"] = f"{actor}-{TODAY:%Y%m%d}"
    json.dump(spec, open(out, "w"), indent=2, ensure_ascii=False)
    print(f"{actor}: wrote {out} ({spec['id']}): {spec['title']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
