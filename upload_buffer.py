"""Post a rendered Short to TikTok + YouTube Shorts through Buffer's API (free plan works).

Env: BUFFER_CHANNEL_MATCH (part of the channel name, e.g. "side hustles"; needed once several accounts share a network),
     BUFFER_API_KEY (scopes: posts write, assets:write/read), BUFFER_SERVICES (default "tiktok,youtube"),
     BUFFER_DELAY_MIN (minutes from now to publish, default 3)
Usage: python upload_buffer.py specs/x.json out/x/video.mp4
       python upload_buffer.py --schema     (print metadata input types, for debugging)
"""
import base64, datetime as dt, json, os, sys, time
import requests

API = "https://api.buffer.com"
UPLOADS = "https://uploads.buffer.com/uploads"


def gql(query, variables=None):
    r = requests.post(API, json={"query": query, "variables": variables or {}}, timeout=60,
                      headers={"Authorization": f"Bearer {os.environ['BUFFER_API_KEY']}", "Content-Type": "application/json"})
    if r.status_code >= 300:
        sys.exit(f"Buffer API {r.status_code}: {r.text[:800]}")
    data = r.json()
    if data.get("errors"):
        raise RuntimeError(json.dumps(data["errors"])[:1500])
    return data["data"]


def input_type(name):
    q = """query($n:String!){ __type(name:$n){ name inputFields{ name type{ name kind ofType{ name kind ofType{ name kind } } } } } }"""
    return gql(q, {"n": name})["__type"]


def type_name(t):
    while t and not t.get("name"):
        t = t.get("ofType")
    return t and t["name"]


def org_id():
    return gql("query{ account{ organizations{ id name } } }")["account"]["organizations"][0]["id"]


def channels(org):
    q = "query($o:OrganizationId!){ channels(input:{organizationId:$o}){ id name service isQueuePaused } }"
    try:
        return gql(q, {"o": org})["channels"]
    except RuntimeError:
        q = q.replace("OrganizationId!", "String!")
        return gql(q, {"o": org})["channels"]


def upload(video, org):
    size = os.path.getsize(video)
    meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in
                    (("filename", os.path.basename(video)), ("organizationId", org)))
    with open(video, "rb") as f:
        r = requests.post(UPLOADS, data=f, timeout=600, headers={
            "Authorization": f"Bearer {os.environ['BUFFER_API_KEY']}", "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream", "Upload-Length": str(size), "Upload-Metadata": meta})
    if r.status_code not in (200, 201):
        sys.exit(f"upload failed {r.status_code}: {r.text[:800]}")
    asset = r.json()
    asset = asset.get("asset", asset)
    for _ in range(60):
        if asset.get("status", "ready") == "ready":
            return asset["id"]
        time.sleep(5)
        asset = gql("query($i:String!){ asset(id:$i){ id status } }", {"i": asset["id"]})["asset"]
    sys.exit("asset never became ready")


def metadata_for(service, spec):
    """Build per-network metadata from the live schema, so a renamed field doesn't break posting."""
    meta = input_type("PostInputMetaData")
    if not meta:
        return None
    field = next((f for f in meta["inputFields"] if f["name"].lower() == service), None)
    if not field:
        return None
    sub = input_type(type_name(field["type"]))
    names = {f["name"] for f in (sub or {}).get("inputFields", [])}
    m = {}
    if "title" in names:
        m["title"] = spec["title"][:100]
    if service == "youtube":
        for k, v in (("categoryId", "28"), ("privacy", "public"), ("madeForKids", False), ("notifySubscribers", True)):
            if k in names:
                m[k] = v
    if service == "tiktok":
        for k in ("isAiGenerated", "aiGenerated", "isAIGC"):
            if k in names:
                m[k] = True
    return {service: m} if m else None


def caption(service, spec):
    """Per-network text. TikTok: hook + link + disclosure + 3-5 hashtags. YouTube: full description (+#shorts in title)."""
    if spec.get("caption_" + service):
        return spec["caption_" + service]
    tags = " ".join("#" + t.lstrip("#") for t in spec.get("hashtags", []))
    if service == "tiktok" and spec.get("link"):
        return f"{spec['title'].strip()}\n\n{spec['description'].strip()}\n\n{tags}".strip()
    if service == "tiktok":
        hook = spec["title"].replace("#shorts", "").strip()
        link = "https://" + spec["actorUrl"] if spec.get("actorUrl") else ""
        return f"{hook}\n\nTool: {link}\nNo income guarantee. AI voiceover.\n\n{tags}".strip()
    desc = spec["description"]
    if tags and tags not in desc:
        desc += "\n\n" + tags
    return spec["title"] + "\n\n" + desc


def main(spec_path, video):
    spec = json.load(open(spec_path))
    org = org_id()
    chans = channels(org)
    want = os.environ.get("BUFFER_SERVICES", "tiktok,youtube").split(",")
    asset_id = upload(video, org)
    due = (dt.datetime.utcnow() + dt.timedelta(minutes=int(os.environ.get("BUFFER_DELAY_MIN", "3")))).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    mutation = """mutation($input: CreatePostInput!){ createPost(input:$input){
        ... on PostActionSuccess { post { id text } } ... on MutationError { message } } }"""
    ok = True
    for service in want:
        match = os.environ.get("BUFFER_CHANNEL_MATCH", "").lower().replace(".", " ").replace("_", " ")
        ch = next((c for c in chans if c["service"].lower() == service
                   and (not match or match in c["name"].lower().replace(".", " ").replace("_", " "))), None)
        if not ch:
            print(f"skip {service}: no connected channel"); ok = False; continue
        text = caption(service, spec)
        inp = {"text": text[:2200 if service == "tiktok" else 5000], "channelId": ch["id"], "schedulingType": "automatic",
               "mode": "customScheduled", "dueAt": due, "assets": [{"video": {"id": asset_id}}]}
        md = metadata_for(service, spec)
        if md:
            inp["metadata"] = md
        res = gql(mutation, {"input": inp})["createPost"]
        if "post" in res:
            print(f"{service}: scheduled post {res['post']['id']} at {due}")
        else:
            print(f"{service}: ERROR {res.get('message')}"); ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    if sys.argv[1] == "--schema":
        for n in ("CreatePostInput", "PostInputMetaData"):
            print(json.dumps(input_type(n), indent=1))
    else:
        main(sys.argv[1], sys.argv[2])
