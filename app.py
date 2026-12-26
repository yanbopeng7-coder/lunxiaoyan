# -*- coding: utf-8 -*-
"""论小研 · AI 科研论文辅助平台"""
from __future__ import print_function

import json
import os
import time
import uuid

from flask import Flask, Response, jsonify, render_template, request, send_from_directory, stream_with_context
from werkzeug.utils import secure_filename

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    pass

from engine import DEMO_THESIS, health_status, iter_chat_stream, iter_evaluate_stream, parse_bytes, run_module


def ensure_demo_docx():
    path = os.path.join(DEMO_DIR, u"计算机专业本科毕业论文初稿.docx")
    if os.path.isfile(path):
        return
    try:
        from docx import Document

        doc = Document()
        doc.add_heading(u"计算机专业本科毕业论文初稿", level=0)
        for line in DEMO_THESIS.splitlines():
            doc.add_paragraph(line)
        doc.save(path)
    except Exception:
        pass

ROOT = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(ROOT, "data", "uploads")
HISTORY_DIR = os.path.join(ROOT, "data", "history")
DEMO_DIR = os.path.join(ROOT, "static", "demo")

for d in (UPLOAD_DIR, HISTORY_DIR, DEMO_DIR):
    if not os.path.isdir(d):
        os.makedirs(d)

ensure_demo_docx()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


def _cors_origin():
    origin = request.headers.get("Origin") or ""
    if origin in (
        "https://yanbopeng7-coder.github.io",
        "http://127.0.0.1:8080",
        "http://localhost:8080",
    ):
        return origin
    if origin.endswith(".github.io"):
        return origin
    return ""


@app.after_request
def _no_cache(resp):
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    allow = _cors_origin()
    if allow:
        resp.headers["Access-Control-Allow-Origin"] = allow
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Pinggy-No-Screen"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
        resp.headers["Vary"] = "Origin"
    return resp


@app.route("/api/<path:_any>", methods=["OPTIONS"])
@app.route("/api", methods=["OPTIONS"])
def api_options(_any=None):
    return Response("", status=204)


def _json(data, code=200):
    return Response(
        json.dumps(data, ensure_ascii=False),
        status=code,
        mimetype="application/json; charset=utf-8",
    )


@app.route("/")
def index():
    resp = Response(render_template("index.html"), mimetype="text/html; charset=utf-8")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.after_request
def _fresh_assets(resp):
    path = request.path or ""
    if path == "/" or path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/health")
def api_health():
    return _json(health_status())


@app.route("/api/demo-thesis")
def api_demo_thesis():
    return _json(
        {
            "filename": u"计算机专业本科毕业论文初稿.docx",
            "text": DEMO_THESIS,
        }
    )


@app.route("/static/demo/<path:name>")
def demo_file(name):
    return send_from_directory(DEMO_DIR, name, as_attachment=True)


@app.route("/api/arxiv")
def api_arxiv():
    """代理 arXiv Atom API，供 Pages/浏览器检索（规避 CORS）。"""
    import re
    import xml.etree.ElementTree as ET

    import requests as _req

    q = (request.args.get("q") or "").strip()
    year = (request.args.get("year") or "").strip()
    cat = (request.args.get("cat") or "").strip()
    max_results = min(int(request.args.get("max") or 8), 20)
    if not q:
        return _json({"ok": False, "error": u"缺少 q", "items": []}, 400)
    # 若像 arXiv id
    if re.match(r"^\d{4}\.\d{4,5}(v\d+)?$", q):
        url = "http://export.arxiv.org/api/query?id_list=%s" % q
    else:
        from urllib.parse import quote

        clauses = ["all:" + quote(q)]
        if re.match(r"^[A-Za-z]{2}\.[A-Za-z]{2}$", cat):
            clauses.append("cat:" + cat)
        if re.match(r"^\d{4}$", year):
            clauses.append("submittedDate:[%s01010000 TO %s12312359]" % (year, year))
        url = (
            "http://export.arxiv.org/api/query?search_query=%s&start=0&max_results=%s"
            % ("+AND+".join(clauses), max_results)
        )
    try:
        resp = _req.get(url, timeout=25)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        items = []
        for entry in root.findall("a:entry", ns):
            title = (entry.findtext("a:title", default="", namespaces=ns) or "").strip()
            summary = (entry.findtext("a:summary", default="", namespaces=ns) or "").strip()
            published = (entry.findtext("a:published", default="", namespaces=ns) or "")[:10]
            authors = [
                (a.findtext("a:name", default="", namespaces=ns) or "")
                for a in entry.findall("a:author", ns)
            ]
            aid = ""
            pdf = ""
            github = ""
            for link in entry.findall("a:link", ns):
                href = link.attrib.get("href") or ""
                if link.attrib.get("type") == "application/pdf" or link.attrib.get("title") == "pdf":
                    pdf = href
                if "arxiv.org/abs/" in href:
                    aid = href.rstrip("/").split("/")[-1]
            if not aid:
                id_full = entry.findtext("a:id", default="", namespaces=ns) or ""
                aid = id_full.rstrip("/").split("/")[-1]
            # 简易 GitHub 启发：摘要中的链接
            gm = re.search(r"https?://github\.com/[^\s)]+", summary)
            if gm:
                github = gm.group(0)
            items.append(
                {
                    "id": aid,
                    "title": re.sub(r"\s+", " ", title),
                    "authors": ", ".join([a for a in authors if a][:6]),
                    "summary": re.sub(r"\s+", " ", summary)[:1200],
                    "published": published,
                    "pdf": pdf or ("https://arxiv.org/pdf/%s" % aid if aid else ""),
                    "github": github,
                }
            )
        return _json({"ok": True, "items": items, "source": "arxiv"})
    except Exception as e:
        return _json({"ok": False, "error": str(e), "items": []}, 502)


@app.route("/api/parse", methods=["POST"])
def api_parse():
    f = request.files.get("file")
    if not f or not f.filename:
        return _json({"ok": False, "error": u"请选择文件"}, 400)
    filename = f.filename
    data = f.read()
    try:
        text = parse_bytes(filename, data)
    except Exception as e:
        return _json({"ok": False, "error": str(e)}, 400)
    safe = secure_filename(filename) or "upload.txt"
    saved = "%s_%s" % (int(time.time()), safe)
    path = os.path.join(UPLOAD_DIR, saved)
    with open(path, "wb") as out:
        out.write(data)
    return _json({"ok": True, "filename": filename, "text": text, "chars": len(text)})


@app.route("/api/run", methods=["POST"])
def api_run():
    body = request.get_json(silent=True) or {}
    action = body.get("action") or "chat"
    try:
        result = run_module(action, body)
    except Exception as e:
        return _json({"ok": False, "error": str(e)}, 500)
    result["ok"] = True
    result["action"] = action
    return _json(result)


@app.route("/api/chat-stream", methods=["POST"])
def api_chat_stream():
    body = request.get_json(silent=True) or {}

    def generate():
        mode = ""
        try:
            for kind, piece in iter_chat_stream(body):
                if not piece:
                    continue
                if kind != mode:
                    mode = kind
                    yield u"\n【思考】\n" if kind == "think" else u"\n【回答】\n"
                yield piece
        except Exception as e:
            try:
                with open(os.path.join(os.path.dirname(__file__), "data", "llm_error.log"), "a", encoding="utf-8") as f:
                    f.write("chat-stream | %s | %s\n" % (type(e).__name__, e))
            except Exception:
                pass

    return Response(stream_with_context(generate()), mimetype="text/plain; charset=utf-8")


@app.route("/api/evaluate-stream", methods=["POST"])
def api_evaluate_stream():
    body = request.get_json(silent=True) or {}

    def generate():
        mode = ""
        try:
            for kind, piece in iter_evaluate_stream(body):
                if not piece:
                    continue
                if kind != mode:
                    mode = kind
                    yield u"\n【思考】\n" if kind == "think" else u"\n【回答】\n"
                yield piece
        except Exception as e:
            try:
                with open(os.path.join(os.path.dirname(__file__), "data", "llm_error.log"), "a", encoding="utf-8") as f:
                    f.write("evaluate-stream | %s | %s\n" % (type(e).__name__, e))
            except Exception:
                pass

    return Response(stream_with_context(generate()), mimetype="text/plain; charset=utf-8")


@app.route("/api/llm", methods=["POST"])
def api_llm():
    """OpenAI 兼容代理：给 GitHub Pages 绕过智谱 CORS，密钥只用服务端 .env。"""
    import requests as _req

    body = request.get_json(silent=True) or {}
    model = body.get("model") or "deepseek-flash"
    header_key = (request.headers.get("Authorization") or "").replace("Bearer", "").strip()
    # 按模型分流到对应厂商，密钥只用服务端环境变量
    url = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
    key = os.environ.get("ZHIPU_API_KEY") or header_key
    groq_key = os.environ.get("GROQ_API_KEY")
    deepseek_key = os.environ.get("DEEPSEEK_API_KEY")
    if str(model).startswith("deepseek"):
        url = "https://api.deepseek.com/chat/completions"
        key = deepseek_key or header_key
    elif str(model).startswith("openai/") or str(model).startswith("qwen/"):
        if groq_key:
            url = "https://api.groq.com/openai/v1/chat/completions"
            key = groq_key
    if not key:
        return _json({"error": {"message": "missing api key"}}, 401)
    try:
        upstream = _req.post(
            url,
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
            json=body,
            timeout=90,
        )
        return Response(
            upstream.content,
            status=upstream.status_code,
            mimetype="application/json; charset=utf-8",
        )
    except Exception as e:
        return _json({"error": {"message": str(e)}}, 502)


@app.route("/api/history", methods=["GET", "POST", "DELETE"])
def api_history():
    path = os.path.join(HISTORY_DIR, "history.json")
    records = []
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                records = json.load(f)
        except Exception:
            records = []
    if request.method == "GET":
        module = request.args.get("module")
        if module:
            records = [r for r in records if r.get("module") == module]
        return _json({"ok": True, "records": records[:80]})
    if request.method == "DELETE":
        hid = (request.get_json(silent=True) or {}).get("id")
        if hid:
            records = [r for r in records if r.get("id") != hid]
        else:
            records = []
        with open(path, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        return _json({"ok": True})
    item = request.get_json(silent=True) or {}
    item["id"] = item.get("id") or uuid.uuid4().hex[:12]
    item["ts"] = item.get("ts") or int(time.time() * 1000)
    records.insert(0, item)
    records = records[:120]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    return _json({"ok": True, "id": item["id"]})


if __name__ == "__main__":
    ensure_demo_docx()
    print(u"论小研已启动：http://127.0.0.1:8080")
    app.run(host="127.0.0.1", port=8080, debug=False, threaded=True)
