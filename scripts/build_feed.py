#!/usr/bin/env python3
"""Collects stories from the sources in SOURCES and writes data/news.json.

Standard library only, so it runs anywhere Python 3.9+ does (including GitHub Actions).
Edit SOURCES / TOPICS below to change what shows up in the app.
"""
import concurrent.futures as cf
import email.utils
import gzip
import hashlib
import html
import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "news.json")
UA = "Mozilla/5.0 (compatible; PersonalNewsReader/1.0)"


def gnews(query, days=2):
    q = f"{query} when:{days}d"
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"})


# key: (display name, feed url, default topics, options)
#   only_matching: keep only stories that match one of your topics (for broad feeds)
#   max_age_days:  how old a story can be and still show
#   opinion:       mark as opinion/commentary
SOURCES = [
    # ---- Palestine & the region ----
    ("mondoweiss", "Mondoweiss", gnews("site:mondoweiss.net", 4), ["palestine"], {"limit": 12}),
    ("ei", "Electronic Intifada", "https://electronicintifada.net/rss.xml", ["palestine"], {}),
    ("dropsite", "Drop Site News", "https://www.dropsitenews.com/feed", [], {}),
    ("972", "+972 Magazine", "https://www.972mag.com/feed/", ["palestine"], {}),
    ("mee", "Middle East Eye", "https://www.middleeasteye.net/rss", [], {}),
    ("memo", "Middle East Monitor", "https://www.middleeastmonitor.com/feed/", [], {"limit": 20}),
    ("aljazeera", "Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", [], {"only_matching": True}),
    # ---- Reuters (no public feed, so via Google News) ----
    ("reuters", "Reuters", gnews('site:reuters.com (Gaza OR "West Bank" OR Palestinian OR Palestinians)'), [], {"limit": 15, "only_matching": True}),
    ("reuters", "Reuters", gnews("site:reuters.com (Israel OR Lebanon OR Syria OR Iran OR Yemen OR Iraq)"), [], {"limit": 12, "only_matching": True}),
    ("reuters", "Reuters", gnews('site:reuters.com (Congress OR Senate OR "White House" OR Democrats OR Democratic)'), [], {"limit": 15, "only_matching": True}),
    # ---- Commentary you follow ----
    ("zeteo", "Zeteo", "https://zeteo.com/feed", [], {"opinion": True, "max_age_days": 21}),
    ("lefthook", "The Left Hook", "https://thelefthook.substack.com/feed", [], {"opinion": True, "max_age_days": 21}),
    ("intercept", "The Intercept", "https://theintercept.com/feed/?rss", [], {}),
    ("prem", "Prem Thakker", gnews('"Prem Thakker"', 14), [], {"opinion": True, "max_age_days": 21, "limit": 8, "trusted": True}),
    # ---- U.S. politics ----
    ("commondreams", "Common Dreams", "https://www.commondreams.org/feeds/feed.rss", [], {"only_matching": True}),
    ("politico", "Politico", "https://rss.politico.com/congress.xml", ["congress"], {"limit": 15}),
    ("news", "Progressive wins", gnews('("Justice Democrats" OR "Progressive Caucus" OR "Working Families Party" OR Mamdani OR "El-Sayed" OR "progressive Democrat" OR "progressive Democrats")', 3), ["progressives"], {"limit": 20, "trusted": True}),
    ("news", "Campus & protests", gnews('("pro-Palestinian" OR "pro-Palestine" OR "Students for Justice in Palestine") (protest OR rally OR encampment OR march OR students)', 3), ["protests", "palestine"], {"limit": 20, "trusted": True}),
    # ---- Muslim America ----
    ("yaqeen", "Yaqeen Institute", "https://yaqeeninstitute.org/feed.xml", ["muslim"], {"max_age_days": 150, "limit": 5, "opinion": True}),
    ("muslimmatters", "MuslimMatters", "https://muslimmatters.org/feed/", ["muslim"], {"max_age_days": 21}),
    ("cair", "CAIR", "https://www.cair.com/feed/", ["muslim"], {"max_age_days": 14}),
    ("news", "Muslim America", gnews('("American Muslims" OR "Muslim Americans" OR "Muslim American" OR CAIR OR Islamophobia)', 3), ["muslim"], {"limit": 15, "trusted": True}),
]

# News-search results are kept only from these outlets (edit freely).
TRUSTED = {
    "reuters", "associated press", "ap news", "npr", "pbs", "the guardian", "the new york times", "the washington post",
    "politico", "axios", "the hill", "nbc news", "cbs news", "abc news", "cnn", "msnbc", "al jazeera", "al jazeera english",
    "middle east eye", "the intercept", "zeteo", "drop site news", "the nation", "jacobin", "common dreams", "huffpost",
    "vox", "the new republic", "truthout", "democracy now!", "mondoweiss", "+972 magazine", "the new arab",
    "mother jones", "rolling stone", "prism", "in these times", "religion news service", "bloomberg", "los angeles times",
    "detroit free press", "the detroit news", "time", "the atlantic", "propublica", "middle east monitor", "anadolu ajansı",
    "anadolu agency", "trt world", "jewish currents", "arab american news", "the arab american news", "muslimmatters",
    "city & state ny", "gothamist", "the city", "michigan advance", "bolts", "newsweek", "usa today", "bbc", "bbc news",
    "the independent", "electronic intifada", "the forward", "teen vogue", "the 19th", "chicago tribune", "the boston globe",
    "new york daily news", "san francisco chronicle", "the philadelphia inquirer", "minnesota reformer", "the american prospect",
    "slate", "the daily beast", "mediaite", "semafor", "business insider", "fortune", "the economist", "financial times",
}

# Keywords (lowercase, matched as word prefixes) that put a story under each topic.
TOPICS = {
    "palestine": ["gaza", "palestin", "west bank", "rafah", "khan younis", "jenin", "nablus", "ramallah", "hebron",
                  "unrwa", "settler", "hamas", "occupied territor", "deir al-balah", "jabalia", "tulkarm", "masafer yatta",
                  "east jerusalem", "al-aqsa", "nakba", "genocide"],
    "protests": ["protest", "encampment", "demonstrat", "rally", "rallies", "sit-in", "boycott", "divest", "bds",
                 "students for justice", "jewish voice for peace", "uncommitted"],
    "mideast": ["israel", "iran", "lebanon", "syria", "yemen", "houthi", "hezbollah", "iraq", "egypt", "jordan",
                "saudi", "qatar", "emirat", "uae", "middle east", "netanyahu", "tehran", "beirut", "damascus"],
    "democrats": ["democrat", "dnc", "schumer", "jeffries", "pelosi", "harris", "newsom", "buttigieg", "shapiro", "whitmer"],
    "progressives": ["progressive", "socialist", "dsa", "ocasio-cortez", "aoc", "mamdani", "sanders", "bernie", "el-sayed",
                     "tlaib", "ilhan omar", "justice democrats", "working families", "squad", "summer lee", "jayapal"],
    "whitehouse": ["white house", "trump", "vance", "executive order", "oval office", "administration", "cabinet", "pentagon"],
    "congress": ["congress", "senate", "senator", "house speaker", "capitol hill", "filibuster", "rep.",
                 "house democrats", "house republicans", "midterm", "appropriations", "speaker johnson"],
    "muslim": ["muslim", "islam", "mosque", "cair", "imam", "ramadan", "quran", "qur'an", "hijab", "sharia", "eid "],
}

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "media": "http://search.yahoo.com/mrss/",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "dc": "http://purl.org/dc/elements/1.1/",
}


def ssl_ctx():
    for cafile in (os.environ.get("SSL_CERT_FILE"), "/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
        if cafile and os.path.exists(cafile):
            return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


CTX = ssl_ctx()


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=25, context=CTX) as r:
        return ungzip(r.read())


def ungzip(b):
    # Some sites compress their reply even when not asked to.
    return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b


TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
IMG_RE = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.I)


def clean(text):
    text = html.unescape(TAG_RE.sub(" ", text or ""))
    return WS_RE.sub(" ", text).strip()


def trim(text, limit=300):
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    if end > limit * 0.5:
        return cut[: end + 1]
    return cut[: cut.rfind(" ")].rstrip(",;:—-") + "…"


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    try:
        d = email.utils.parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def text_of(el, path):
    found = el.find(path, NS)
    return (found.text or "") if found is not None and found.text else ""


def find_image(el, raw_html):
    for path in ("media:content", "media:thumbnail", "media:group/media:content"):
        for m in el.findall(path, NS):
            url = m.get("url")
            medium = m.get("medium", "image")
            if url and (medium == "image" or re.search(r"\.(jpe?g|png|webp)", url, re.I)):
                return url
    for enc in el.findall("enclosure"):
        if enc.get("type", "").startswith("image") and enc.get("url"):
            return enc.get("url")
    m = IMG_RE.search(raw_html or "")
    if m and not re.search(r"(pixel|tracker|feeds\.feedburner|emoji|gravatar|1x1)", m.group(1), re.I):
        return html.unescape(m.group(1))
    return None


def classify(text, defaults):
    t = " " + text.lower() + " "
    topics = list(defaults)
    for topic, words in TOPICS.items():
        if topic in topics:
            continue
        for w in words:
            if re.search(r"(?<![a-z])" + re.escape(w), t):
                topics.append(topic)
                break
    # A protest story only counts as a Palestine protest if Palestine/Israel/Gaza is in it.
    if "protests" in topics and not re.search(r"palestin|gaza|israel|zionis", t):
        topics.remove("protests")
    return topics


def parse_feed(key, name, url, defaults, opts):
    raw = fetch(url)
    root = ET.fromstring(raw)
    is_gnews = "news.google.com" in url
    entries = root.findall(".//item") or root.findall(".//atom:entry", NS)
    now = datetime.now(timezone.utc)
    max_age = timedelta(days=opts.get("max_age_days", 7))
    out = []
    for el in entries:
        title = clean(text_of(el, "title") or text_of(el, "atom:title"))
        link = text_of(el, "link").strip()
        if not link:
            l = el.find("atom:link", NS)
            link = l.get("href") if l is not None else ""
        desc_html = text_of(el, "content:encoded") or text_of(el, "description") or text_of(el, "atom:summary") or text_of(el, "atom:content")
        date = parse_date(text_of(el, "pubDate") or text_of(el, "dc:date") or text_of(el, "atom:published") or text_of(el, "atom:updated"))
        if not title or not link or not date or now - date > max_age:
            continue
        source = name
        summary = ""
        if is_gnews:
            src = el.find("source")
            if src is not None and src.text:
                source = src.text.strip()
                if title.endswith(" - " + source):
                    title = title[: -len(" - " + source)]
            if not title.strip(" -") or source.lower().endswith("store"):
                continue
            if opts.get("trusted") and source.lower() not in TRUSTED:
                continue
            key_for = re.sub(r"[^a-z0-9]", "", source.lower())[:16] or key
        else:
            summary = clean(text_of(el, "description") or desc_html)
            summary = re.sub(r"^Submitted by .*? on \w{3}, \d\d/\d\d/\d{4} - \d\d:\d\d\s*", "", summary)
            summary = re.sub(r"\s*The post .{0,200} appeared first on .*$", "", summary)
            summary = trim(re.sub(r"\s*(\[…\]|\[\.\.\.\]|Continue reading.*)$", "…", summary))
            # some feeds repeat the title as the description
            if summary.lower().startswith(title.lower()[:40]):
                summary = trim(summary[len(title):].strip(" -–—:")) if len(summary) > len(title) + 40 else ""
            key_for = key
        topics = classify(title + " " + summary + " " + clean(desc_html)[:400], defaults)
        if opts.get("only_matching") and not topics:
            continue
        if not topics:
            topics = ["world"] if not opts.get("opinion") else []
        out.append({
            "id": hashlib.sha1(link.encode()).hexdigest()[:12],
            "title": title,
            "summary": summary,
            "url": link,
            "source": source,
            "sourceKey": key_for,
            "time": date.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "image": None if is_gnews else find_image(el, desc_html),
            "topics": topics,
            "opinion": bool(opts.get("opinion")),
        })
    out.sort(key=lambda x: x["time"], reverse=True)
    return out[: opts.get("limit", 25)]


def norm_title(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())[:70]


OG_RE = re.compile(r"<meta[^>]+(?:property|name)=[\"'](?:og:image|twitter:image)(?::src)?[\"'][^>]*>", re.I)
CONTENT_RE = re.compile(r"content=[\"']([^\"']+)[\"']", re.I)


def page_image(url):
    """The photo a site shows when its link is shared (og:image), read from the top of the article."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=12, context=CTX) as r:
        raw = r.read()
        head = ungzip(raw)[:250_000].decode("utf-8", "ignore")
    for tag in OG_RE.findall(head):
        m = CONTENT_RE.search(tag)
        if m and m.group(1).startswith("http") and not re.search(r"(logo|default|placeholder|favicon)", m.group(1).split("?")[0].rsplit("/", 1)[-1], re.I):
            return html.unescape(m.group(1))
    return None


def fill_images(items):
    # Reuse photos found on earlier runs so each article page is read only once.
    known = {}
    try:
        with open(OUT, encoding="utf-8") as fh:
            known = {i["id"]: i for i in json.load(fh)["items"]}
    except Exception:
        pass
    todo = []
    for it in items:
        if it["image"]:
            continue
        old = known.get(it["id"], {})
        if old.get("image"):
            it["image"] = old["image"]
        elif old.get("looked"):
            it["looked"] = True  # already checked on an earlier run; no photo there
        elif "news.google.com" not in it["url"]:
            todo.append(it)
    def one(it):
        it["looked"] = True
        try:
            it["image"] = page_image(it["url"])
        except Exception:
            pass
    with cf.ThreadPoolExecutor(10) as ex:
        list(ex.map(one, todo[:150]))
    print(f"  looked up photos for {len(todo[:150])} stories, found {sum(1 for i in todo[:150] if i['image'])}")


def main():
    results, errors = [], []
    with cf.ThreadPoolExecutor(12) as ex:
        futs = {ex.submit(parse_feed, *s): s for s in SOURCES}
        for f in cf.as_completed(futs):
            s = futs[f]
            try:
                items = f.result()
                results.extend(items)
                print(f"  ok   {len(items):3d}  {s[1]}")
            except Exception as e:
                errors.append(s[1])
                print(f"  FAIL       {s[1]}: {e}", file=sys.stderr)

    # A news-search story from an outlet we already follow directly is a duplicate.
    seen, items = set(), []
    for it in sorted(results, key=lambda x: (x["image"] is None, x["time"])):
        k = norm_title(it["title"])
        if k in seen or it["id"] in seen:
            continue
        seen.add(k)
        seen.add(it["id"])
        items.append(it)
    items.sort(key=lambda x: x["time"], reverse=True)
    items = items[:450]
    if len(items) < 20:
        sys.exit(f"Only {len(items)} stories; keeping the previous feed.")
    fill_images(items)

    data = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "count": len(items),
            "failed": errors, "items": items}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote {len(items)} stories to {OUT}" + (f" ({len(errors)} sources failed)" if errors else ""))


if __name__ == "__main__":
    main()
