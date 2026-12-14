"""处置中心操作知识库：读取 content/ 下的 Markdown，提供分类浏览、角色筛选和中文搜索。
内容改动后刷新页面即可生效，不需要重启。"""
import os
import re
from pathlib import Path

import markdown
from flask import Flask, abort, jsonify, render_template, request, url_for

BASE = Path(__file__).resolve().parent
CONTENT = Path(os.environ.get("KB_CONTENT_DIR", BASE / "content"))
ROLES = ["经办人", "复核人", "团队管理员"]
# 演示模式：True 时，“待上线”的条目按“已生效”显示，不出现待上线标签和提示。
# 正式给同事使用前，请改成 False。
HIDE_PENDING = True

app = Flask(__name__)
_cache = {"sig": None, "docs": []}


def parse_front_matter(text):
    meta, body = {}, text
    if text.startswith("---"):
        parts = text.split("\n---", 1)
        if len(parts) == 2:
            for line in parts[0].splitlines()[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    v = v.strip()
                    if v.startswith("[") and v.endswith("]"):
                        v = [x.strip() for x in v[1:-1].split(",") if x.strip()]
                    meta[k.strip()] = v
            body = parts[1].lstrip("\n")
    return meta, body


def grams(s):
    s = re.sub(r"\s+", "", s.lower())
    return {s[i:i + 2] for i in range(len(s) - 1)} or ({s} if s else set())


def plain(md):
    t = re.sub(r"```.*?```", " ", md, flags=re.S)
    t = re.sub(r"[#>*`|\-]", " ", t)
    return re.sub(r"\s+", " ", t)


FILLERS = ["怎么样", "怎么办", "怎么", "如何", "能不能", "可不可以", "是不是", "有没有", "请问", "一下",
           "可以", "能够", "什么", "为什么", "是否", "吗", "呢", "吧", "啊", "的", "了", "我", "要", "想", "是", "用", "会", "就"]


def q_pieces(q):
    """去掉标点和语气词，剩下的关键词片段。"""
    q = re.sub(r"[^\w]", "", q.lower())
    for w in FILLERS:
        q = q.replace(w, " ")
    return [p for p in q.split() if len(p) > 1]


def q_grams(q):
    out = set()
    for piece in q_pieces(q):
        out |= grams(piece)
    return out


def clean_line(line):
    line = line.strip()
    if not line or line[0] in "|#" or line.startswith("```"):
        return ""
    line = re.sub(r"^([-*+]|\d+[.、)])\s*", "", line)
    return re.sub(r"[*`]", "", line).strip()


def lead_line(lines, qg, heading=""):
    """在命中的段落里，挑出和问题最贴近的一句，当作“直接回答”。"""
    if heading == "步骤" and len(lines) > 1:
        text = "共 %d 步：" % len(lines) + " → ".join(l.rstrip("。") for l in lines)
        return text if len(text) <= 110 else text[:110].rstrip("，、；;, →") + "…"
    best, best_score = "", -1
    for line in lines:
        score = len(qg & grams(line))
        if score > best_score:
            best, best_score = line, score
    if len(best) > 110:
        best = best[:110].rstrip("，、；;, ") + "…"
    return best


def make_sections(body):
    """按“## 小标题”把条目切成段落，问答时按段落找答案。"""
    body = re.sub(r"^#\s+.+\n?", "", body, count=1, flags=re.M)
    parts = re.split(r"(?m)^##\s+(.+?)\s*$", body)
    raw = []
    if parts[0].strip():
        raw.append(("概述", parts[0].strip()))
    for i in range(1, len(parts), 2):
        raw.append((parts[i].strip(), parts[i + 1].strip() if i + 1 < len(parts) else ""))
    secs = []
    for h, b in raw:
        text = plain(h + " " + b)
        lines = [x for x in (clean_line(l) for l in b.splitlines()) if x]
        secs.append({"heading": h, "md": b, "lines": lines, "g": grams(text), "g_head": grams(h)})
    return secs


def load_docs():
    files = sorted(CONTENT.glob("*/*.md"))
    sig = tuple((str(f), f.stat().st_mtime) for f in files)
    if sig == _cache["sig"]:
        return _cache["docs"]
    docs = []
    for f in files:
        meta, body = parse_front_matter(f.read_text(encoding="utf-8"))
        if HIDE_PENDING and "待上线" in str(meta.get("status", "")):
            meta["status"] = "已生效"
        m = re.search(r"^#\s+(.+)$", body, re.M)
        title = meta.get("title") or (m.group(1) if m else f.stem)
        text = plain(body)
        docs.append({
            "slug": f"{f.parent.name}/{f.stem}",
            "category": re.sub(r"^\d+-", "", f.parent.name),
            "cat_dir": f.parent.name,
            "title": title,
            "meta": meta,
            "roles": meta.get("roles", ["全部"]) if isinstance(meta.get("roles"), list) else ["全部"],
            "body": body,
            "text": text,
            "g_title": grams(title),
            "g_body": grams(text),
            "sections": make_sections(body),
        })
    _cache.update(sig=sig, docs=docs)
    return docs


def role_ok(doc, role):
    return not role or "全部" in doc["roles"] or role in doc["roles"]


def search(q, role):
    q = q.strip()
    qg = grams(q)
    out = []
    if not qg:
        return out
    ql = q.lower()
    for d in load_docs():
        if not role_ok(d, role):
            continue
        hit = len(qg & (d["g_title"] | d["g_body"])) / len(qg)
        if hit < 0.5 and ql not in d["text"].lower():
            continue
        score = 3 * len(qg & d["g_title"]) + len(qg & d["g_body"])
        score += 10 if ql in d["title"].lower() else 0
        score += 5 if ql in d["text"].lower() else 0
        i = d["text"].lower().find(ql)
        if i < 0:
            first = next((g for g in qg if g in d["text"].lower()), None)
            i = d["text"].lower().find(first) if first else 0
        snippet = d["text"][max(0, i - 30): i + 90].strip()
        out.append((score, d, snippet))
    out.sort(key=lambda x: -x[0])
    return out


def ask(q, role, limit=3):
    """第一层问答：不用 AI 模型，从知识库里找出最相关的段落，原文摆出来并标明来源。"""
    qg = q_grams(q)
    if not qg:
        return []
    pieces = q_pieces(q)
    howto = any(w in q for w in ("怎么", "如何", "怎样", "步骤", "操作", "流程"))
    found = []
    for d in load_docs():
        if not role_ok(d, role):
            continue
        for s in d["sections"]:
            hit = len(qg & (s["g"] | d["g_title"])) / len(qg)
            if hit < 0.4:
                continue
            score = len(qg & s["g"]) + 3 * len(qg & d["g_title"]) + 2 * len(qg & s["g_head"])
            title_l = d["title"].lower()
            for pc in pieces:
                score += 4 if pc in title_l else 0
                score += 2 if pc in s["heading"].lower() else 0
            if howto and s["heading"] == "步骤":
                score += 4
            found.append((score, d, s))
    found.sort(key=lambda x: -x[0])
    top = found[0][0] if found else 0
    found = [f for f in found if f[0] >= 0.4 * top]
    picked, per_doc = [], {}
    for score, d, s in found:
        if per_doc.get(d["slug"], 0) >= 2:
            continue
        per_doc[d["slug"]] = per_doc.get(d["slug"], 0) + 1
        picked.append({
            "doc": d,
            "heading": s["heading"],
            "lines": s["lines"],
            "html": markdown.markdown(s["md"], extensions=["tables", "fenced_code"]),
        })
        if len(picked) >= limit:
            break
    return picked


def hot_questions(role, n=6):
    out = []
    for cat in ("常见问题", "操作任务", "规则与概念"):
        for d in load_docs():
            if d["category"] == cat and role_ok(d, role) and d["title"] not in out:
                out.append(d["title"])
    return out[:n]


def build_result(q, role):
    picked = ask(q, role)
    qg = q_grams(q)
    answers = []
    for p in picked:
        d = p["doc"]
        answers.append({
            "title": d["title"], "url": url_for("entry", slug=d["slug"]), "heading": p["heading"],
            "html": p["html"], "category": d["category"], "roles": "、".join(d["roles"]),
            "pending": "待上线" in d["meta"].get("status", ""),
        })
    lead = None
    if picked:
        d = picked[0]["doc"]
        lead = {"text": lead_line(picked[0]["lines"], qg, picked[0]["heading"]), "title": d["title"],
                "url": url_for("entry", slug=d["slug"]), "heading": picked[0]["heading"]}
    used = {p["doc"]["slug"] for p in picked}
    used_titles = {p["doc"]["title"] for p in picked}
    cand = []
    for d in load_docs():
        if d["slug"] in used or d["category"] == "版本变更" or not role_ok(d, role):
            continue
        sc = 3 * len(qg & d["g_title"]) + len(qg & d["g_body"])
        if sc > 0:
            cand.append((sc, d["title"]))
    cand.sort(reverse=True)
    related = [t for _, t in cand[:3]]
    for t in hot_questions(role, 8):
        if len(related) >= 3:
            break
        if t not in related and t not in used_titles and t != q:
            related.append(t)
    return {"answers": answers, "lead": lead, "related": related}


CAT_STYLE = {"规则与概念": ("📘", "规则、口径和术语"), "操作任务": ("🧭", "一步步照着做"),
             "常见问题": ("💬", "高频疑问速查"), "版本变更": ("🕘", "需求上线后哪里变了")}


@app.context_processor
def inject():
    return {"roles": ROLES, "role": request.args.get("role", "")}


@app.route("/")
def index():
    role = request.args.get("role", "")
    docs = [d for d in load_docs() if role_ok(d, role)]
    cats = {}
    for d in docs:
        cats.setdefault(d["cat_dir"], {"name": d["category"], "n": 0})["n"] += 1
    for c in cats.values():
        c["icon"], c["desc"] = CAT_STYLE.get(c["name"], ("📄", ""))
    stats = {
        "total": len(docs), "cats": len(cats),
        "roles": len(ROLES),
    }
    return render_template("index.html", cats=sorted(cats.items()), stats=stats,
                           hot=hot_questions(role))


@app.route("/category/<cat_dir>")
def category(cat_dir):
    role = request.args.get("role", "")
    docs = [d for d in load_docs() if d["cat_dir"] == cat_dir and role_ok(d, role)]
    if not docs and not (CONTENT / cat_dir).is_dir():
        abort(404)
    name = re.sub(r"^\d+-", "", cat_dir)
    return render_template("list.html", title=name, docs=docs, results=None, q="")


@app.route("/search")
def search_view():
    q = request.args.get("q", "")
    role = request.args.get("role", "")
    res = search(q, role)
    return render_template("list.html", title=f"搜索：{q}", docs=[], results=res, q=q)


@app.route("/ask")
def ask_view():
    q = request.args.get("q", "").strip()
    role = request.args.get("role", "")
    return render_template("ask.html", q=q, hot=hot_questions(role))


@app.route("/api/ask")
def api_ask():
    return jsonify(build_result(request.args.get("q", "").strip(), request.args.get("role", "")))


@app.route("/entry/<path:slug>")
def entry(slug):
    for d in load_docs():
        if d["slug"] == slug:
            html = markdown.markdown(d["body"], extensions=["tables", "fenced_code"])
            return render_template("entry.html", d=d, html=html)
    abort(404)


@app.route("/healthz")
def healthz():
    return "ok"


if __name__ == "__main__":
    app.run(host=os.environ.get("KB_HOST", "0.0.0.0"), port=int(os.environ.get("KB_PORT", "8000")))
