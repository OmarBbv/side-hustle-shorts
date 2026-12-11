"""Daily trend / competitor brief for one niche: what short videos in this niche get views right now.

Uses Claude with the server-side web search tool. Prints a compact JSON brief (also written to the given path).
Usage: python research.py <niche: sidehustle|gram> <out.json>      Env: ANTHROPIC_API_KEY
"""
import json, os, sys, datetime as dt

NICHES = {
    "sidehustle": "TikTok and YouTube Shorts about side hustles / making money online with data, freelancing, lead "
                  "generation, selling simple services to small businesses (faceless, voiceover + on-screen numbers).",
    "gram": "TikTok videos promoting iPhone apps, especially private browsers, ad blockers, saving videos to watch "
            "offline, iPhone tips and hidden features (faceless, screen-recording style).",
}

PROMPT = """You are a short-video growth analyst. Today is {today}. Niche: {niche}

Search the web for what is working NOW in this niche (last 3 months): viral examples and competitor accounts,
creator breakdowns of their hooks, retention advice, trending formats, ideal length, caption and hashtag patterns.
Prefer concrete evidence (view counts, named accounts, dated articles). Then return ONLY a JSON object:
{{"hooks": [8 hook templates that are getting views, e.g. "Stop scrolling if you ...", with a short why],
  "formats": [4 formats with structure in one line each],
  "length_sec": [min, max],
  "first_second": "what must happen in the first second",
  "retention": [4 concrete tricks to keep people watching to the end],
  "topics": [6 angles in this niche that are trending now],
  "hashtags": [8 hashtags currently used by top videos in this niche, without #],
  "avoid": [4 things that kill reach in this niche],
  "evidence": [up to 6 {{"claim": "...", "source": "url"}}]}}
No income promises, nothing sexual, no copyrighted content ideas."""


def run(niche, out):
    import anthropic
    client = anthropic.Anthropic(timeout=600)
    msgs = [{"role": "user", "content": PROMPT.format(today=dt.date.today().isoformat(), niche=NICHES[niche])}]
    tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": 8}]
    for _ in range(4):  # resume on pause_turn
        resp = client.messages.create(model=os.environ.get("RESEARCH_MODEL", "claude-opus-5-5"), max_tokens=16000,
                                      output_config={"effort": "medium"}, tools=tools, messages=msgs)
        if resp.stop_reason != "pause_turn":
            break
        msgs = msgs[:1] + [{"role": "assistant", "content": resp.content}]
    text = "".join(b.text for b in resp.content if b.type == "text")
    brief = json.loads(text[text.find("{"): text.rfind("}") + 1])
    json.dump(brief, open(out, "w"), indent=1, ensure_ascii=False)
    print(json.dumps(brief, ensure_ascii=False)[:3000])


if __name__ == "__main__":
    try:
        run(sys.argv[1], sys.argv[2])
    except Exception as e:
        print("research failed:", str(e)[:300])
        json.dump({}, open(sys.argv[2], "w"))
