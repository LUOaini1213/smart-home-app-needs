"""调用本机大模型（Ollama）给一条评论挑类别，并核对它抄的原话。

一条评论：把类别定义和评论拼成提示词，要求按固定的 JSON 结构回答；格式不对重问一次；
抄的话在原文里找不到，就丢掉那个类别。改自作者的另一个仓 strategy-game-feedback，去掉了「找不到就再问一次」。
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from . import evidence
from .text import full_text

URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen3.5:4b"
MAX_CHARS = 900         # 更长的评论只给模型看前面这么多字，结果里会记下来
NUM_PREDICT = 220


def system_prompt(body: str, cats: dict) -> str:
    lines = "\n".join(f"- {k}：{v['name']}。{v['def']} 不算：{v['not']}" for k, v in cats.items())
    return body.replace("{categories}", lines)


def schema(cats: dict) -> dict:
    item = {"type": "object", "properties": {"label": {"type": "string", "enum": list(cats)}, "quote": {"type": "string"}},
            "required": ["label", "quote"]}
    return {"type": "object", "properties": {"problems": {"type": "array", "maxItems": 5, "items": item},
                                             "leaving": {"type": "boolean"}}, "required": ["problems", "leaving"]}


def ollama(messages: list[dict], fmt: dict, timeout: float = 60.0) -> dict:
    body = {"model": MODEL, "messages": messages, "stream": False, "think": False, "keep_alive": "5m", "format": fmt,
            "options": {"temperature": 0, "seed": 1, "num_ctx": 4096, "num_predict": NUM_PREDICT}}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:     # noqa: S310 本机地址
        d = json.loads(r.read())
    return {"content": d["message"]["content"], "out": d.get("eval_count")}


def preload(gpu_layers: int, timeout: float = 120.0) -> None:
    """先把模型装进显卡。正式请求里不再写层数，不然每次都会重新装。"""
    body = {"model": MODEL, "prompt": "", "keep_alive": "5m", "options": {"num_gpu": gpu_layers, "num_ctx": 4096}}
    req = urllib.request.Request(URL.replace("/chat", "/generate"), json.dumps(body).encode(), {"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=timeout).read()     # noqa: S310 本机地址


def parse(content: str, cats: dict) -> tuple[list[dict], bool] | None:
    """格式对就返回 ([{label, quote}], 有没有说要走)，不对返回 None。类别不在清单里也算格式不对。"""
    try:
        d = json.loads(content)
        out, leaving = [{"label": x["label"], "quote": x["quote"]} for x in d["problems"]], d["leaving"]
    except (ValueError, KeyError, TypeError):
        return None
    good = isinstance(leaving, bool) and all(x["label"] in cats and isinstance(x["quote"], str) for x in out)
    return (out, leaving) if good else None


def classify(review: dict, system: str, cats: dict, *, ask=ollama, clock=time.time) -> dict:
    """返回的 final 是核对过原话之后留下的类别；dropped 是原话对不上、被丢掉的。"""
    source, t0 = full_text(review)[:MAX_CHARS], clock()
    messages = [{"role": "system", "content": system}, {"role": "user", "content": f"评论：\n{source}"}]
    rec = {"key": review["key"], "status": "no_result", "final": [], "dropped": [], "quotes": [], "leaving": False, "bad_format": 0,
           "errors": 0, "cut": len(full_text(review)) > MAX_CHARS}
    for _ in range(2):
        try:
            r = ask(messages, schema(cats))
        except (TimeoutError, urllib.error.URLError):
            rec["errors"] += 1
            continue
        answer = parse(r["content"], cats)
        if answer is None:
            rec["bad_format"] += 1
            continue
        items, rec["leaving"] = answer
        rec["status"] = "ok"
        rec["quotes"] = [{**x, "check": evidence.check(x["quote"], source)} for x in items]
        rec["final"] = sorted({x["label"] for x in rec["quotes"] if x["check"] != "made_up"})
        rec["dropped"] = sorted({x["label"] for x in rec["quotes"]} - set(rec["final"]))
        break
    rec["seconds"] = round(clock() - t0, 2)
    return rec
