"""Pull views/likes of our sent Buffer posts (TikTok + YouTube) so each new script can learn from what worked.

Env: BUFFER_API_KEY (personal key; metrics need the insightsRead scope). Writes state/performance.json.
Usage: python stats.py            prints a short summary; never fails the workflow.
"""
import json, os, sys
from upload_buffer import gql, org_id, channels

Q = """query($o:OrganizationId!,$c:[ChannelId!],$a:String){ posts(input:{organizationId:$o, filter:{status:[sent], channelIds:$c}}, first:50, after:$a){
  edges{ node{ id text dueAt channelId metricsUpdatedAt metrics{ type value } } } pageInfo{ endCursor hasNextPage } } }"""


def sent_posts(org, ch):
    out, after = [], None
    for _ in range(6):
        d = gql(Q, {"o": org, "c": [ch], "a": after})["posts"]
        for e in d["edges"]:
            n = e["node"]
            m = {x["type"]: x["value"] for x in (n.get("metrics") or [])}
            out.append({"id": n["id"], "text": (n.get("text") or "")[:300], "dueAt": n.get("dueAt"),
                        "views": m.get("views") or m.get("impressions") or 0, "likes": m.get("reactions") or 0,
                        "shares": m.get("shares") or 0, "comments": m.get("comments") or 0,
                        "avgWatchSec": m.get("averageTimeWatched")})
        if not d["pageInfo"]["hasNextPage"]:
            break
        after = d["pageInfo"]["endCursor"]
    return out


def main():
    try:
        org = org_id()
        perf = {}
        for c in channels(org):
            perf[f'{c["service"]}:{c["name"]}'] = sent_posts(org, c["id"])
    except Exception as e:  # missing insightsRead scope, API change...
        print("stats unavailable:", str(e)[:300])
        return
    os.makedirs("state", exist_ok=True)
    json.dump(perf, open("state/performance.json", "w"), indent=1, ensure_ascii=False)
    for k, posts in perf.items():
        v = sum(p["views"] or 0 for p in posts)
        print(f"{k}: {len(posts)} posts, {v} views")


def notes(channel_match, n=4):
    """Best and worst hooks for a channel, as prompt text."""
    try:
        perf = json.load(open("state/performance.json"))
    except Exception:
        return ""
    posts = [p for k, ps in perf.items() if channel_match in k.lower() for p in ps if p.get("views") is not None]
    if len(posts) < 3:
        return ""
    posts.sort(key=lambda p: p["views"] or 0, reverse=True)
    fmt = lambda p: f'- {p["views"]} views, {p["likes"]} likes, avg watch {p.get("avgWatchSec")}s: {p["text"][:140]!r}'
    return ("OUR RESULTS SO FAR (learn from them: copy what the top posts did, avoid what the bottom posts did)\nTop:\n"
            + "\n".join(fmt(p) for p in posts[:n]) + "\nBottom:\n" + "\n".join(fmt(p) for p in posts[-n:]))


if __name__ == "__main__":
    main()
