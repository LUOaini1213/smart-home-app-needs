"""从苹果应用商店公开的评论订阅源取评论。只有这个文件会联网取评论。

订阅源里带有昵称和个人页网址，一读到就丢掉，不写进任何文件。
评论编号换成 SHA-256 的前 16 位，用来去重和对照，不保留原编号。
改自作者的另一个仓 strategy-game-feedback（同样的订阅源，那边一次取一页，这边几页同时取）。
"""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET  # noqa: S405 内容来自苹果官方订阅源

# 同一份「最新在前」的评论有几种网址写法，各自单独缓存。一种返回空页时，换一种常常就有。
VARIANTS = ("sortby=mostrecent/xml", "sortby=mostrecent/json", "xml", "json")
ATOM, IM = "{http://www.w3.org/2005/Atom}", "{http://itunes.apple.com/rss}"
URL = "https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/{variant}"
MAX_PAGES = 10          # 订阅源最多给 10 页，每页 50 条
USER_AGENT = "smart-home-app-needs/1.0 (personal study)"


def review_key(country: str, app_id: str, review_id: str) -> str:
    return hashlib.sha256(f"{country}:{app_id}:{review_id}".encode()).hexdigest()[:16]


def _label(entry: dict, name: str) -> str:
    v = entry.get(name)
    return (v.get("label") or "") if isinstance(v, dict) else ""


def minimise(entry: dict, app: str, country: str, app_id: str) -> dict:
    """只留下分析要用的字段。昵称、个人页网址、原始编号都不留。"""
    rid = _label(entry, "id")
    if not rid:
        raise ValueError("评论没有编号")
    stars = int(_label(entry, "im:rating"))
    if not 1 <= stars <= 5:
        raise ValueError(f"星级不在 1 到 5 之间：{stars}")
    return {"key": review_key(country, app_id, rid), "app": app, "country": country,
            "date": _label(entry, "updated")[:10], "stars": stars, "version": _label(entry, "im:version"),
            "title": _label(entry, "title"), "text": _label(entry, "content")}


def parse_xml(text: str) -> dict:
    """XML 写法转成和 JSON 写法一样的结构，后面共用一套处理。昵称在这一步就不读。"""
    root = ET.fromstring(text)      # noqa: S314
    entries = []
    for e in root.findall(f"{ATOM}entry"):
        rating = e.find(f"{IM}rating")
        if rating is None:
            continue
        body = next((c.text for c in e.findall(f"{ATOM}content") if c.get("type") == "text"), "")
        entries.append({"id": {"label": e.findtext(f"{ATOM}id")}, "im:rating": {"label": rating.text},
                        "im:version": {"label": e.findtext(f"{IM}version")},
                        "updated": {"label": e.findtext(f"{ATOM}updated")},
                        "title": {"label": e.findtext(f"{ATOM}title")}, "content": {"label": body}})
    return {"feed": {"entry": entries, "link": [{"attributes": dict(x.attrib)} for x in root.findall(f"{ATOM}link")]}}


def parse_page(payload: dict, app: str, country: str, app_id: str) -> list[dict]:
    entries = payload.get("feed", {}).get("entry", [])
    if isinstance(entries, dict):       # 一页只有一条时，苹果不放进列表
        entries = [entries]
    return [minimise(e, app, country, app_id) for e in entries if "im:rating" in e]


def last_page(payload: dict) -> int | None:
    """订阅源自己说一共有几页。没说就返回 None。"""
    for x in payload.get("feed", {}).get("link", []):
        a = x.get("attributes", {})
        m = re.search(r"page=(\d+)", a.get("href", "")) if a.get("rel") == "last" else None
        if m:
            return int(m.group(1))
    return None


def http_page(url: str, timeout: float = 20.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:     # noqa: S310 固定的 https 网址
        text = r.read().decode("utf-8")
    return parse_xml(text) if url.endswith("xml") else json.loads(text)


def dedupe(reviews: list[dict]) -> list[dict]:
    """同一条评论会出现在相邻两页或两次抓取里，留先见到的那条。"""
    seen, out = set(), []
    for r in reviews:
        if r["key"] not in seen:
            seen.add(r["key"])
            out.append(r)
    return out


def sweep(todo: list[tuple[str, str, int]], apps: dict, *, on_page, get=http_page, workers: int = 4, pause: float = 0.6,
          start: int = 0, skip=lambda item: False, deadline: float | None = None, clock=time.time, sleep=time.sleep) -> dict:
    """一圈一圈地取。订阅源时好时坏：同一个网址这一分钟是空页，下一分钟又有内容。
    所以每一圈把还没取到的页各试一次，每圈换一种网址写法，取到一页就划掉。skip 说不用取的页跳过。返回还没取到的页和请求次数。"""
    left, lasts, tried, got = list(todo), {}, 0, 0

    def one(item, variant):
        app, country, page = item
        url = URL.format(country=country, page=page, app_id=apps[app]["app_id"], variant=variant)
        try:
            payload = get(url)
            rows, last = parse_page(payload, app, country, apps[app]["app_id"]), last_page(payload)
        except Exception:       # noqa: BLE001 网络或格式错误，下一圈再试
            rows, last = [], None
        sleep(pause)
        return item, rows, last

    r = start
    while left and (deadline is None or clock() < deadline):
        variant = VARIANTS[r % len(VARIANTS)]
        with cf.ThreadPoolExecutor(workers) as ex:
            for item, rows, last in ex.map(lambda x: one(x, variant), list(left)):
                tried += 1
                if not rows:
                    continue
                got += 1
                on_page(item, rows)
                left.remove(item)
                if last:
                    lasts[item[:2]] = last
        left = [x for x in left if x[2] <= lasts.get(x[:2], MAX_PAGES) and not skip(x)]
        r += 1
        if deadline is None:
            break
    return {"left": left, "last": lasts, "requests": tried, "pages_with_data": got, "rounds": r}
