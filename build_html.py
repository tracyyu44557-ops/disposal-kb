"""把 content/ 下的 Markdown 打包成一个可双击打开的单文件 HTML。
用法：py build_html.py   （Mac 用 python3 build_html.py）
生成：处置中心知识库.html（放在本文件夹里）
"""
import json
import re
from pathlib import Path

import markdown

BASE = Path(__file__).resolve().parent
CONTENT = BASE / "content"
OUT = BASE / "处置中心知识库.html"
ROLES = ["经办人", "复核人", "团队管理员"]
# 演示模式：True 时，“待上线”的条目按“已生效”显示。正式给同事使用前改成 False。
HIDE_PENDING = True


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


def plain(md):
    t = re.sub(r"```.*?```", " ", md, flags=re.S)
    t = re.sub(r"[#>*`|\-]", " ", t)
    return re.sub(r"\s+", " ", t)


def clean_line(line):
    line = line.strip()
    if not line or line[0] in "|#" or line.startswith("```"):
        return ""
    line = re.sub(r"^([-*+]|\d+[.、)])\s*", "", line)
    return re.sub(r"[*`]", "", line).strip()


def make_sections(body):
    body = re.sub(r"^#\s+.+\n?", "", body, count=1, flags=re.M)
    parts = re.split(r"(?m)^##\s+(.+?)\s*$", body)
    raw = []
    if parts[0].strip():
        raw.append(("概述", parts[0].strip()))
    for i in range(1, len(parts), 2):
        raw.append((parts[i].strip(), parts[i + 1].strip() if i + 1 < len(parts) else ""))
    return [{"heading": h, "html": markdown.markdown(b_, extensions=["tables", "fenced_code"]),
             "text": plain(h + " " + b_),
             "lines": [x for x in (clean_line(l) for l in b_.splitlines()) if x]} for h, b_ in raw]


docs = []
for f in sorted(CONTENT.glob("*/*.md")):
    meta, body = parse_front_matter(f.read_text(encoding="utf-8"))
    if HIDE_PENDING and "待上线" in str(meta.get("status", "")):
        meta["status"] = "已生效"
    m = re.search(r"^#\s+(.+)$", body, re.M)
    title = meta.get("title") or (m.group(1) if m else f.stem)
    roles = meta.get("roles") if isinstance(meta.get("roles"), list) else ["全部"]
    docs.append({
        "slug": f"{f.parent.name}/{f.stem}",
        "catDir": f.parent.name,
        "category": re.sub(r"^\d+-", "", f.parent.name),
        "title": title,
        "roles": roles,
        "meta": {k: v for k, v in meta.items() if isinstance(v, str)},
        "html": markdown.markdown(body, extensions=["tables", "fenced_code"]),
        "text": plain(body),
        "sections": make_sections(body),
    })

cats = []
for d in docs:
    if d["catDir"] not in [c["dir"] for c in cats]:
        cats.append({"dir": d["catDir"], "name": d["category"]})

data = json.dumps({"docs": docs, "cats": cats, "roles": ROLES}, ensure_ascii=False).replace("</", "<\\/")
html = open(BASE / "html_template.html", encoding="utf-8").read()
html = html.replace("/*__EXTRA_CSS__*/", (BASE / "static" / "extra.css").read_text(encoding="utf-8"))
html = html.replace("/*__CHAT_JS__*/", (BASE / "static" / "chat.js").read_text(encoding="utf-8"))
html = html.replace("/*__DATA__*/null", data)
OUT.write_text(html, encoding="utf-8")
print(f"已生成：{OUT}（共 {len(docs)} 条内容）")
