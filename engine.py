# -*- coding: utf-8 -*-
"""论小研：文档解析、国内大模型接入与演示回退。"""
from __future__ import print_function

import datetime
import hashlib
import json
import os
import re
import time

import requests

from extras import EXTRA_PROMPTS, extra_demos

# 复用连接，避免每次对话都重新握手。
_http = requests.Session()
_http.trust_env = False

# 智谱密钥只调智谱。两个通义千问走硅基流动，要另一把密钥。
FREE_MODELS = {
    "deepseek-flash": {"api": "deepseek-flash", "thinking": True, "provider": "deepseek"},
    "glm-4-flash": {"api": "glm-4-flash", "thinking": False, "provider": "zhipu"},
    "glm-4-flash-250414": {"api": "glm-4-flash-250414", "thinking": False, "provider": "zhipu"},
    "glm-4.7-flash": {"api": "glm-4.7-flash", "thinking": True, "provider": "zhipu"},
    "glm-4.5-flash": {"api": "glm-4.5-flash", "thinking": True, "provider": "zhipu"},
    "glm-z1-flash": {"api": "glm-z1-flash", "thinking": True, "provider": "zhipu"},
    "qwen25-7b": {"api": "Qwen/Qwen2.5-7B-Instruct", "thinking": False, "provider": "silicon"},
    "qwen35-4b": {"api": "Qwen/Qwen3.5-4B", "thinking": True, "provider": "silicon"},
    "groq-qwen38": {"api": "qwen/qwen3.8-27b", "thinking": False, "provider": "groq"},
    "groq-gpt120": {"api": "openai/gpt-oss-120b", "thinking": False, "provider": "groq"},
}

PROVIDERS = {
    "deepseek": {
        "url": "https://api.deepseek.com/chat/completions",
        "env": "DEEPSEEK_API_KEY",
    },
    "zhipu": {
        "url": "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        "env": "ZHIPU_API_KEY",
    },
    "silicon": {
        "url": "https://api.siliconflow.cn/v1/chat/completions",
        "env": "SILICONFLOW_API_KEY",
    },
    "groq": {
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "env": "GROQ_API_KEY",
    },
}

MODELS = [
    {
        "id": "deepseek-flash",
        "name": "DeepSeek V4.1 Flash",
        "tag": "最快，推荐",
        "vendor": "DeepSeek",
        "desc": "当前 Flash 版本，适合对话、评估和长回答",
    },
    {
        "id": "glm-4-flash",
        "name": "智谱清言 4-Flash",
        "tag": "备用",
        "vendor": "智谱 AI",
        "desc": "短回复快，适合对话和改写",
    },
    {
        "id": "glm-4-flash-250414",
        "name": "智谱清言 4-Flash-250414",
        "tag": "长文本",
        "vendor": "智谱 AI",
        "desc": "上下文更长，适合整章对照",
    },
    {
        "id": "glm-4.7-flash",
        "name": "智谱清言 4.7-Flash",
        "tag": "写作",
        "vendor": "智谱 AI",
        "desc": "中文写作和结构更稳",
    },
    {
        "id": "glm-4.5-flash",
        "name": "智谱清言 4.5-Flash",
        "tag": "均衡",
        "vendor": "智谱 AI",
        "desc": "评估、大纲和文献整理",
    },
    {
        "id": "glm-z1-flash",
        "name": "智谱清言 Z1-Flash",
        "tag": "深度推理",
        "vendor": "智谱 AI",
        "desc": "先推理再回答，适合审稿和答辩",
    },
    {
        "id": "qwen25-7b",
        "name": "通义千问 2.5-7B",
        "tag": "对话",
        "vendor": "阿里云",
        "desc": "通义小模型，适合问答和改写",
    },
    {
        "id": "qwen35-4b",
        "name": "通义千问 3.5-4B",
        "tag": "写作",
        "vendor": "阿里云",
        "desc": "通义轻量模型，适合段落写作",
    },
    {
        "id": "groq-qwen38",
        "name": "通义千问 3.8-27B",
        "tag": "Groq",
        "vendor": "Groq",
        "desc": "通义 27B，由 Groq 托管",
    },
    {
        "id": "groq-gpt120",
        "name": "GPT-OSS 120B",
        "tag": "长文",
        "vendor": "Groq",
        "desc": "开源大模型，适合较长回答",
    },
]

DEMO_THESIS = """题目：基于深度学习的校园行人检测与轨迹分析系统

摘要：随着智慧校园建设推进，传统监控依赖人工值守，漏检率高。本文设计并实现了一套基于 YOLOv8 的校园行人检测与轨迹分析系统，结合 ByteTrack 完成多目标跟踪，并在自建校园数据集上验证。实验表明，模型 mAP@0.5 达到 86.4%，较基线提升 4.7 个百分点。但摘要对创新点、实验设置与局限交代不足，讨论部分偏描述性。

关键词：行人检测；YOLOv8；多目标跟踪；智慧校园

1 绪论
校园安防与人流管理对实时行人感知提出需求。现有方案多直接套用通用检测器，对遮挡、逆光、小目标适应性不足。本文研究目标是构建面向校园场景的检测-跟踪-分析流水线。

2 相关工作
综述了 Faster R-CNN、YOLO 系列与 DeepSORT / ByteTrack。文献覆盖较全，但对校园特定场景的对比实验偏少，缺少与 Transformer 检测器的讨论。

3 方法设计
系统包括数据增强、YOLOv8n 检测、ByteTrack 跟踪与热力分析模块。创新点表述停留在“结合现有方法”，差异化论证不足。

4 实验验证
数据集含 8 个校园场景、12,400 张标注图像。对比 YOLOv5s、YOLOv7-tiny。给出精确率、召回率与 FPS，但缺少消融实验与误差分析。

5 总结与展望
验证了方法可行性，未来将引入夜间红外数据与隐私脱敏。参考文献格式混用 GB/T 7714 与会议默认格式，部分条目缺卷期页码。

参考文献
[1] Redmon J, Farhadi A. YOLOv3: An Incremental Improvement[J]. arXiv, 2018.
[2] Zhang Y, et al. ByteTrack: Multi-Object Tracking by Associating Every Detection Box[C]//ECCV, 2022.
[3] 王磊. 智慧校园视频监控关键技术研究[D]. 某大学, 2023.
"""

SYSTEM_PROMPTS = {
    "chat": "你是论小研，面向本科生和研究生的科研论文助手。先看清用户这一句在问什么，再直接回答。问候、身份、计算、日期这类短问题立刻作答，不要先写一段思考。只有问题明确指向已上传文稿时才结合文稿。文稿没有的实验数字不要编。回答用中文。问题需要展开时把理由和做法写清楚；问题本身很简单时用一两句话回答。",
    "evaluate": "你是论文评审。先完整阅读文稿并思考，再写出完整评阅。评阅按选题、结构、方法、实验、写作分别展开，每一部分用单独的小标题，小标题单独成行，段与段之间空一行。每一部分写出文中依据、存在的问题和可执行的修改意见，不要只给结论或短评。文稿没有的实验数字不要编。",
    "outline": "你是科研写作规划助手。按用户给出的主题写 5 章大纲和 3 个研究问题。每一章的 points 至少 140 个汉字，写清本章要回答的问题、要放的图表和不能写进本章的内容。题目里没有的任务不要写进方法：作物病害不要写行人跟踪，翻译或摘要任务不要写检测。研究问题写成完整问句。严禁编造论文题名、作者和会议。没有文献列表时，文献区写「待补充检索」。只输出 JSON，字段为 topic、chapters[{title,points}]、questions[{q}]。",
    "coach": "你是论文写作导师。引导题、参考表述和改写都要紧扣学生的题目。参考表述不少于 280 字，包含问题现象、与基线的一处差异、准备用的指标，并写出可以接着改的句子。题目里没有的任务不要写进去。没有实验表就不要写具体百分点。不要打分。",
    "polish": "你是学术中文润色编辑。分析语言、逻辑、学术表达，给 0-10 分，列出至少 4 条亮点、逻辑通顺度、至少 4 条优化方向，并给出不少于 180 字的改写示例。每条意见写成完整句子。JSON。",
    "abstract": "你是学报编辑。按题目写中文摘要和英文摘要，每篇不少于 280 字，包含问题、方法、数据划分、要报告的指标和局限。数字只能来自用户文稿；文稿里没有的百分点不要编。再给 3 到 5 个关键词。",
    "refs": "你是参考文献编辑，按 GB/T 7714—2025 顺序编码制整理条目，不要再用 GB/T 7714—2015。西文个人责任者姓仅首字母大写，名缩写为首字母且不加下点。预印本用 PP/OL，不要标成 EB/OL。标准只写标准编号和标准名称。纠正残缺字段，并逐条写出校验说明，不要只给整理后的列表。",
    "path": "你是研究生导师。根据专业、技能、兴趣与作业文本，给出短期（3个月）与中长期（1-2年）科研路径。每一阶段写清要读的材料、要做的练习和验收标准，不要只列标题。",
    "submit": "你是投稿顾问。对照期刊/学位规范与论文初稿，给出格式、内容侧重、结构优化建议。每条建议写清对应文稿位置和改法，不要只列条目名。",
    "reviewer": "你按指定审稿人风格写评审意见、修改建议与返修提问。总评不少于 220 字，意见和建议都写成完整段落，并指出文稿依据。",
    "retrospect": "你对照多份历史评估/润色记录，总结进步点、遗留问题与后续优化优先级。每一点写清依据哪一次记录，不要只给短标题。",
    "pipeline": "你对论文做全流程体检，输出完整中文报告：综合分、至少 4 条优点、至少 4 条不足、大纲调整、润色要点、文献问题、下一步安排。每一部分写成完整句子，并紧扣这篇文稿。",
    "translate": "你是中英学术翻译。中文稿译成英文，英文稿译成中文。只输出译文，不要抄原文，不要加[1][2]编号，不要写说明。公式、指标符号和专名保持原样。",
}
SYSTEM_PROMPTS.update(EXTRA_PROMPTS)


def model_name(model_id):
    for m in MODELS:
        if m["id"] == model_id:
            return u"%s（%s）" % (m["name"], m["tag"])
    return u"智谱清言 4-Flash（最快，推荐）"


def _clip(text, n=6000):
    text = text or ""
    if len(text) <= n:
        return text
    return text[:n] + u"\n…（原文已截断）"


def _script_counts(text):
    raw = text or u""
    cjk = 0
    latin = 0
    for ch in raw:
        code = ord(ch)
        if 0x4E00 <= code <= 0x9FFF:
            cjk += 1
        elif (65 <= code <= 90) or (97 <= code <= 122):
            latin += 1
    return cjk, latin


def _translate_excerpt(text):
    raw = text or u""
    for mark in (u"摘要", u"Abstract", u"ABSTRACT"):
        idx = raw.find(mark)
        if 0 < idx < 8000:
            raw = raw[idx:]
            break
    return _clip(raw, 3500)


def _translate_instruction(text):
    cjk, latin = _script_counts(text)
    if cjk >= latin:
        return u"下面是中文。请译成英文。只输出英文译文，不要保留中文句子，不要加[1][2]编号，不要写译者说明。专名、公式和 mAP 等符号保持原样。"
    return u"下面是英文。请译成中文。只输出中文译文，不要保留英文句子，不要加[1][2]编号，不要写译者说明。专名、公式和 mAP 等符号保持原样。"


def _translation_missed(src, out):
    sc, sl = _script_counts(src)
    oc, ol = _script_counts(out)
    if sc >= sl:
        return ol < 40 or oc >= ol
    return oc < 20


def parse_bytes(filename, data):
    name = filename or "upload.txt"
    ext = os.path.splitext(name)[1].lower()
    tmp_dir = os.path.join(os.path.dirname(__file__), "data", "uploads")
    if not os.path.isdir(tmp_dir):
        os.makedirs(tmp_dir)
    path = os.path.join(tmp_dir, "tmp_%s%s" % (int(time.time() * 1000), ext or ".txt"))
    with open(path, "wb") as f:
        f.write(data)
    try:
        return parse_path(path, name)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def parse_path(path, original_name=None):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".txt", ".md", ""):
        for enc in ("utf-8", "gbk", "utf-16"):
            try:
                with open(path, "r", encoding=enc) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        with open(path, "rb") as f:
            return f.read().decode("utf-8", "ignore")
    if ext == ".docx":
        from docx import Document

        doc = Document(path)
        parts = [p.text for p in doc.paragraphs if p.text and p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts) or u"（文档无文本段落）"
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(path)
        chunks = []
        for page in reader.pages:
            chunks.append(page.extract_text() or "")
        text = "\n".join(chunks).strip()
        return text or u"（未能从 PDF 提取到文本，请改用 docx/txt）"
    raise ValueError(u"暂不支持该格式，请上传 docx、pdf 或 txt")


def provider_status():
    return {
        "zhipu": bool(os.environ.get("ZHIPU_API_KEY")),
        "silicon": bool(os.environ.get("SILICONFLOW_API_KEY")),
        "groq": bool(os.environ.get("GROQ_API_KEY")),
        "deepseek": bool(os.environ.get("DEEPSEEK_API_KEY")),
        "qwen": bool(os.environ.get("DASHSCOPE_API_KEY")),
        "kimi": bool(os.environ.get("MOONSHOT_API_KEY")),
        "ernie": bool(os.environ.get("BAIDU_API_KEY") and os.environ.get("BAIDU_SECRET_KEY")),
        "spark": bool(os.environ.get("SPARK_API_KEY")),
    }


def health_status():
    status = provider_status()
    online = any(status.values())
    return {
        "ok": True,
        "message": u"服务启动成功、模型加载正常",
        "demo": not online,
        "providers": status,
        "default_model": "deepseek-flash",
        "models": MODELS,
    }


def _strip_think(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    return text.strip()


def _openai_chat(url, api_key, model, messages, extra_headers=None, extra_body=None, max_tokens=1024):
    headers = {
        "Authorization": "Bearer " + api_key,
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": max_tokens,
    }
    if extra_body:
        payload.update(extra_body)
    # 不走系统代理，避免本机 Clash 把智谱请求拖慢
    resp = _http.post(url, headers=headers, json=payload, timeout=180)
    resp.raise_for_status()
    data = resp.json()
    message = data["choices"][0]["message"]
    return _strip_think(message.get("content") or "")


def _ernie_chat(messages):
    key = os.environ.get("BAIDU_API_KEY")
    secret = os.environ.get("BAIDU_SECRET_KEY")
    token_url = (
        "https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id=%s&client_secret=%s"
        % (key, secret)
    )
    token = requests.post(token_url, timeout=20).json().get("access_token")
    if not token:
        raise RuntimeError("ernie token failed")
    url = "https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/completions_pro?access_token=" + token
    ernie_msgs = []
    system = ""
    for m in messages:
        if m["role"] == "system":
            system = m["content"]
        else:
            ernie_msgs.append({"role": m["role"], "content": m["content"]})
    body = {"messages": ernie_msgs}
    if system:
        body["system"] = system
    data = requests.post(url, json=body, timeout=90).json()
    if "result" not in data:
        raise RuntimeError(data.get("error_msg") or "ernie failed")
    return data["result"]


def call_llm(model_id, system, user, history=None, max_tokens=None):
    messages = [{"role": "system", "content": system}]
    if history:
        for h in history[-8:]:
            role = h.get("role") or "user"
            if role == "bot":
                role = "assistant"
            if role not in ("user", "assistant"):
                continue
            content = h.get("content") or ""
            if role == "assistant":
                content = _chat_history_text(content)
            if not content:
                continue
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user})

    chain = [model_id or "deepseek-flash"]
    for backup in ("deepseek-flash", "glm-4-flash", "glm-4-flash-250414"):
        if backup not in chain:
            chain.append(backup)
    tok = max_tokens or 8000
    last_error = None
    for current in chain:
        spec = FREE_MODELS.get(current) or FREE_MODELS["deepseek-flash"]
        provider = PROVIDERS[spec["provider"]]
        key = os.environ.get(provider["env"])
        if not key:
            continue
        extra = None
        if spec["provider"] == "deepseek":
            extra = {"thinking": {"type": "disabled"}}
        elif spec["thinking"] and spec["provider"] == "zhipu":
            extra = {"thinking": {"type": "disabled"}}
        elif spec["thinking"]:
            extra = {"enable_thinking": False}
        try:
            text = _openai_chat(
                provider["url"],
                key,
                spec["api"],
                messages,
                extra_body=extra,
                max_tokens=tok,
            )
            if text:
                return text, False
        except Exception as e:
            last_error = e
            try:
                with open(os.path.join(os.path.dirname(__file__), "data", "llm_error.log"), "a", encoding="utf-8") as f:
                    f.write("%s | %s | %s\n" % (current, type(e).__name__, e))
            except Exception:
                pass
    if last_error is None:
        return None, True
    return None, True


def _chat_history_text(content):
    text = content or ""
    if u"【回答】" in text:
        text = text.split(u"【回答】", 1)[1]
    elif u"【思考】" in text:
        text = ""
    return _strip_think(text).strip()


def _chat_user_text(extra, text, filename):
    question = (extra.get("question") or "").strip()
    paper = text or ""
    # 有的调用会把问题本身再塞进 text，这种不能当成上传论文。
    if paper and question and paper.strip() == question:
        paper = ""
    now = datetime.datetime.now()
    weeks = u"一二三四五六日"
    parts = [
        u"当前时间：%s 星期%s" % (now.strftime("%Y-%m-%d %H:%M"), weeks[now.weekday()]),
        u"用户问题：%s" % (question or paper or u""),
    ]
    if paper:
        parts.append(
            u"用户上传了文稿《%s》。只有当前问题与这篇文稿有关时才使用下面正文：\n%s"
            % (filename or u"文稿", _clip(paper, 24000))
        )
    return u"\n".join(parts)


def iter_chat_stream(payload):
    model_id = payload.get("model") or "deepseek-flash"
    text = payload.get("text") or ""
    filename = payload.get("filename") or ""
    extra = payload.get("extra") or {}
    history = payload.get("history") or []
    user = _chat_user_text(extra, text, filename)
    messages = [{"role": "system", "content": extra.get("system") or SYSTEM_PROMPTS["chat"]}]
    for h in history[-8:]:
        role = h.get("role") or "user"
        if role == "bot":
            role = "assistant"
        if role not in ("user", "assistant"):
            continue
        content = h.get("content") or ""
        if role == "assistant":
            content = _chat_history_text(content)
        if not content:
            continue
        messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user})

    chain = [model_id or "deepseek-flash"]
    for backup in ("deepseek-flash", "glm-4-flash", "glm-4-flash-250414"):
        if backup not in chain:
            chain.append(backup)
    resp = None
    spec = None
    for current in chain:
        spec = FREE_MODELS.get(current) or FREE_MODELS["deepseek-flash"]
        provider = PROVIDERS[spec["provider"]]
        key = os.environ.get(provider["env"])
        if not key:
            continue
        # 对话默认直接回答。只有评估或调用方明确要求时才打开长思考。
        use_thinking = extra.get("thinking")
        if use_thinking is None:
            use_thinking = spec["thinking"] and (extra.get("scene") == "evaluate")
        if current != chain[0]:
            use_thinking = False
        body = {
            "model": spec["api"],
            "messages": messages,
            "temperature": 0.6,
            "max_tokens": 8000,
            "stream": True,
        }
        if spec["provider"] in ("zhipu", "deepseek") and (use_thinking or spec["thinking"] or spec["provider"] == "deepseek"):
            body["thinking"] = {"type": "enabled" if use_thinking else "disabled"}
        elif use_thinking:
            body["enable_thinking"] = True
        try:
            resp = _http.post(
                provider["url"],
                headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                json=body,
                timeout=180,
                stream=True,
            )
            resp.raise_for_status()
            break
        except Exception as e:
            try:
                with open(os.path.join(os.path.dirname(__file__), "data", "llm_error.log"), "a", encoding="utf-8") as f:
                    f.write("%s | %s | %s\n" % (current, type(e).__name__, e))
            except Exception:
                pass
            resp = None
    if resp is None:
        return
    for raw in resp.iter_lines(decode_unicode=True):
        if not raw or not raw.startswith("data:"):
            continue
        data = raw[5:].strip()
        if data == "[DONE]":
            break
        try:
            obj = json.loads(data)
        except Exception:
            continue
        delta = ((obj.get("choices") or [{}])[0].get("delta") or {})
        reasoning = delta.get("reasoning_content") or ""
        content = delta.get("content") or ""
        if reasoning:
            yield ("think", reasoning)
        if content:
            yield ("answer", _strip_think(content) if "<think>" in content else content)


def iter_evaluate_stream(payload):
    model_id = payload.get("model") or "deepseek-flash"
    text = payload.get("text") or ""
    filename = payload.get("filename") or ""
    user = u"文件名：%s\n请先阅读下面全文，思考后再按选题、结构、方法、实验、写作写出完整评阅。每一部分用小标题单独成行，段与段之间空一行，每一部分都要有依据和修改意见：\n%s" % (filename, _clip(text, 40000))
    fake = {
        "model": model_id,
        "text": "",
        "filename": "",
        "extra": {
            "question": user,
            "scene": "evaluate",
            "history": [],
            "system": SYSTEM_PROMPTS["evaluate"],
            "thinking": True,
        },
    }
    for kind, piece in iter_chat_stream(fake):
        yield kind, piece


def _is_demo_thesis(filename, text):
    blob = (filename or "") + (text or "")
    return (u"计算机专业本科毕业论文" in blob) or (u"校园行人检测" in blob)


def _stable(text, lo, hi):
    h = int(hashlib.md5((text or "x").encode("utf-8")).hexdigest()[:8], 16)
    return lo + (h % (hi - lo + 1))


def _guess_topic(text, filename):
    if _is_demo_thesis(filename, text):
        return u"基于深度学习的校园行人检测与轨迹分析"
    first = ""
    for line in (text or "").splitlines():
        line = line.strip()
        if line:
            first = line[:80]
            break
    name = os.path.splitext(filename or "")[0]
    if u"题目" in first or u"基于" in first:
        return re.sub(r"^题目[:：]\s*", "", first)
    if name and name not in (u"upload", u"未命名"):
        return name
    return first or u"未命名研究主题"


def demo_evaluate(text, filename, model_id):
    topic = _guess_topic(text, filename)
    info = _brief(topic, text)
    return {
        "mode": "offline",
        "source": filename or u"未命名文稿",
        "topic": topic,
        "strengths": [
            info["problem"],
            info["method"],
        ],
        "weaknesses": [
            info["metric"],
            u"相关工作如果按年份罗列，看不出本文位置。",
            u"参考文献若混用体例，按 GB/T 7714—2025 重排，缺页码的标出来，不要编页码。",
        ],
        "suggestions": [
            info["zh"],
            u"每一条贡献对应第4章的一列，对不上的句子删掉。",
            u"失败案例要写清错在什么输入上、错成什么、占测试集多少。",
        ],
        "summary": u"文稿《%s》按「%s」做离线检查，不打分。%s"
        % (filename or topic, info["kind"], info["problem"]),
        "model": "",
    }


def _brief(topic, text):
    t = topic or _guess_topic(text, u"") or u"待定题目"
    topic_only = topic or u""
    body = (text or u"").replace(u"摘要：", u"").replace(u"关键词：", u"")
    rows = [
        (u"plant", u"田间病害或作物表型", (u"病虫", u"病害", u"病斑", u"锈病", u"虫害", u"叶病", u"霉病", u"叶片", u"作物", u"农业", u"植物")),
        (u"med", u"医学影像或临床文本", (u"医学", u"病灶", u"影像", u"结节", u"诊断", u"病理", u"CT", u"MRI", u"超声")),
        (u"text", u"文本或语言任务", (u"翻译", u"情感", u"评论", u"文本分类", u"问答", u"语料", u"语言模型")),
        (u"rec", u"推荐", (u"推荐", u"协同过滤", u"点击率")),
        (u"forecast", u"按时间预测", (u"预测", u"时序", u"负荷", u"销量", u"客流")),
        (u"track", u"检测与轨迹", (u"行人", u"轨迹", u"跟踪", u"监控", u"安防")),
        (u"seg", u"图像分割", (u"分割",)),
        (u"detect", u"检测或识别", (u"检测", u"识别", u"监测")),
        (u"cls", u"分类", (u"分类",)),
    ]
    fam, kind = u"plain", u"按题目展开"

    def _hit(source):
        for key, label, words in rows:
            if source and any(w in source for w in words):
                return key, label
        return None

    picked = _hit(topic_only) or _hit(body)
    if picked:
        fam, kind = picked
    has_score = u"86.4" in (text or u"") or u"4.7" in (text or u"")
    spec = {
        u"plant": (u"田间或自然光下的图像", u"裁剪到目标区域并提高小目标或少数类的采样", u"按类别召回和混淆矩阵，检测再报 mAP@0.5", u"按地块或植株划分", u"目标很小、两类外观接近、逆光", u"不写施药建议；题目里没有跟踪就不要写轨迹", [u"公开数据集和真实环境的差距", u"检测或分类基线", u"边缘设备上的速度和误报"]),
        u"med": (u"影像或文本，并能追溯到病人", u"只改和漏诊对应的一处", u"敏感度、特异度或 Dice，并单列少见类型", u"按病人划分，不要按切片随机拆", u"少见类型、不同设备", u"不要写成可以临床使用", [u"采集设备是否相同", u"同任务强基线", u"按病人划分的工作"]),
        u"text": (u"句子、评论或文档", u"只改和错例对应的一处，例如领域词或标签", u"分类报宏平均 F1；翻译对照参考译文；问答要能指回原句", u"同一文档的相邻句不要分到两侧", u"否定句、领域词、过长的句子", u"不要改成图像检测", [u"常用基线", u"不同数据领域的一篇", u"近两年的强基线"]),
        u"rec": (u"用户与物品的交互记录", u"只改排序或召回里的一处", u"Recall@K 或 NDCG，并单独看冷启动", u"按时间切，不能使用未来的交互", u"冷启动、热门物品占满列表", u"不要把随机划分写成线上效果", [u"协同过滤或实际基线", u"数据规模接近的一篇", u"近两年的一篇"]),
        u"forecast": (u"历史序列", u"只改窗口、外部变量或结构中的一处", u"MAE 或 RMSE，并单列高峰时段", u"按时间先后划分，不能打乱后抽测试", u"节假日、突变、没见过的区间", u"不要把训练拟合写成预测能力", [u"序列任务常用基线", u"外部变量不同的一篇", u"近两年的一篇"]),
        u"track": (u"视频或连续帧", u"检测和轨迹关联分开写", u"文稿里的 86.4% 只说明检测，跟踪另报身份切换" if has_score else u"检测报 mAP@0.5，跟踪另报身份切换；正文没有这些数字就不要先写", u"测试相机不要出现在训练集里", u"遮挡、小目标、离开画面再回来", u"题目里没有人脸识别就不要写", [u"检测器及版本", u"跟踪基线", u"场景密度接近的公开数据"]),
        u"seg": (u"图像和标注掩膜", u"只改边界或小区域对应的一处", u"Dice 或 IoU，并单列小区域", u"同一主体的相邻切片不要分到两侧", u"细边界、小区域、标注不一致", u"不要只用总准确率", [u"分割基线", u"标注规范不同的一篇", u"近两年的一篇"]),
        u"detect": (u"图像", u"相对官方默认权重，只改和漏检对应的一处", u"mAP@0.5 与按类别召回，并单列困难样本", u"同一场景不要同时出现在训练和测试", u"小目标、遮挡、分布不同的场景", u"题目里没有跟踪就不要写轨迹", [u"官方检测器及版本", u"同任务不同数据", u"近两年的一篇"]),
        u"cls": (u"一条样本", u"只改和易混类别对应的一处", u"宏平均 F1 和混淆矩阵", u"近重复样本不要分到两侧", u"容易混淆的两类、样本很少的类", u"不要写成检测加跟踪", [u"分类基线", u"类别定义不同的一篇", u"近两年的一篇"]),
        u"plain": (u"实际采集的记录", u"只改和一个可观察失败对应的一处", u"一个主指标加一个失败子集，用该方向已有的指标名", u"测试样本不能在训练里出现过；有时间顺序就按时间切", u"最容易错的三类输入", u"题目里没有的任务不要写进方法", [u"最常用的基线", u"数据假设不同的一篇", u"近两年的一篇"]),
    }[fam]
    inp, change, metric, split, fail, not_do, lines = spec
    chapters = [
        {"title": u"第1章 绪论", "points": u"用「%s」的一个具体失败开头。贡献对应后文的表。%s。" % (t, not_do), "cite": lines[0]},
        {"title": u"第2章 相关工作", "points": u"；".join(lines) + u"。最后写本文不做什么。", "cite": u"不要按年份流水账。"},
        {"title": u"第3章 方法", "points": u"输入是%s。%s。" % (inp, change), "cite": u"画出和基线差在哪一步。"},
        {"title": u"第4章 实验", "points": u"%s。报告%s。失败案例覆盖%s。" % (split, metric, fail), "cite": u"消融一次只改一个因素。"},
        {"title": u"第5章 总结", "points": u"只复述表里已有的数字。局限是%s。" % fail, "cite": u"没有的实验写成尚未完成。"},
    ]
    questions = [
        {"q": u"「%s」里，%s分别把结果拉低多少？" % (t, fail), "hint": u"分列，不要只给一个总数。"},
        {"q": u"删掉这一处改动后，主指标和失败子集哪一个先掉？", "hint": u"用消融。"},
        {"q": split, "hint": u"没有分开就只能叫拟合。"},
    ]
    case = (
        u"试用案例（离线推断，题目「%s」，类型是%s）。数字格写待填，不要先写百分点。\n\n"
        u"一、场景\n输入是%s。最容易失败的是%s。先写清数据从哪来、一条样本长什么样。\n\n"
        u"二、基线只改一处\n基线的名称、版本、输入尺寸留空，由你填入真正复现的配置。本文只改：%s。划分、轮数和阈值与基线相同。\n"
        u"1. 固定划分：%s。\n2. 先跑基线，主指标和失败子集记在同一张表。\n3. 加上这一处再跑一遍。\n4. 消融时只去掉这一处。\n\n"
        u"三、实验表\n组别 | 划分 | 主指标 | 失败子集 | 差别\n"
        u"基线 | 同一划分 | 待填 | 待填 | 默认配置\n本文 | 同一划分 | 待填 | 待填 | 只改一处\n去掉该改动 | 同一划分 | 待填 | 待填 | 消融\n"
        u"主指标：%s。\n\n"
        u"四、可粘贴的方法段\n针对「%s」，输入是%s。现有做法在「%s」上容易失败。本文只改一处：%s。实验与基线使用同一划分，报告主指标和失败子集。表中未填的数字不写入正文。%s。\n\n"
        u"五、失败案例\n从测试集抽出：%s。每类写条数、错成什么、占比、漏掉的后果。没数过就写尚未统计。\n\n"
        u"六、不要写进去\n%s。"
        % (t, kind, inp, fail, change, split, metric, t, inp, fail, change, not_do, fail, not_do)
    )
    return {
        "kind": kind,
        "problem": u"「%s」的输入是%s。%s会让现有做法失败。没有出现在文稿里的百分点不要编。" % (t, inp, fail),
        "method": u"方法只保留一条主线：%s。%s。" % (change, not_do),
        "metric": metric + u"。对照必须是同一划分上的基线。",
        "chapters": chapters,
        "questions": questions,
        "case": case,
        "coach_ref": case,
        "zh": u"「%s」的输入是%s。本文%s。实验上，%s，并报告%s。表里没有的数字不写入摘要。" % (t, inp, change, split, metric),
        "en": u"For the stated topic, name the input, one failure, and one change. Copy numbers only from the result table.",
    }


def demo_outline(topic, text, model_id):
    topic = topic or _guess_topic(text, "")
    info = _brief(topic, text)
    chapters = info["chapters"]
    questions = info["questions"]
    papers = [
        {"title": info["kind"], "meta": u"离线推断，按题目「%s」选择文献，不套另一篇论文" % topic, "why": info["method"]},
        {"title": u"该方向的基线论文", "meta": u"写明你复现的版本和配置", "why": info["metric"]},
        {"title": u"同一任务、不同数据假设的工作", "meta": u"用来写分歧", "why": info["problem"]},
        {"title": u"GB/T 7714—2025 信息与文献 参考文献著录规则", "meta": u"国家标准", "why": u"只约束文献格式，不充当创新点。"},
    ]
    return {
        "mode": "offline",
        "source": "offline",
        "topic": topic,
        "chapters": chapters,
        "papers": papers,
        "questions": questions,
        "sections": [{u"title": u"试用案例", u"pre": info.get("case") or u""}],
        "model": "",
    }


def demo_coach(chapter, answer, model_id, topic=u"", text=u""):
    chapter = chapter or u"绪论 / 创新点"
    info = _brief(topic or chapter, (answer or u"") + u"\n" + (text or u""))
    has_ans = bool((answer or "").strip())
    return {
        "mode": "offline",
        "source": "offline",
        "chapter": chapter,
        "prompt": u"请用一段话说明「%s」：问题现象、和基线的一处差异、准备用什么指标证明。按「%s」写，不要套另一篇论文。" % (topic or chapter, info["kind"]),
        "reference": info["coach_ref"],
        "strengths": [info["problem"], info["method"]] if has_ans else [],
        "weaknesses": [
            u"判断没有放在段首，或改动没有对应到指标。",
            u"文中没有的百分点不要补进去。",
        ] if has_ans else [u"还没有作答。先把参考表述里的数据和基线名称换成你自己的，再提交。"],
        "rewrite": info["coach_ref"],
        "next_chapter": info["chapters"][1]["points"],
        "model": "",
    }


def demo_polish(text, filename, model_id):
    return {
        "mode": "offline",
        "source": filename or u"论文初稿",
        "logic": u"中等偏上：章节顺序完整，但段内常见“本文提出…从而…”空转句，讨论未回应实验数字。",
        "highlights": [
            u"技术主线清楚，检测与跟踪任务边界明确。",
            u"实验部分已出现可引用的核心数字，具备改写成规范摘要的基础。",
        ],
        "directions": [
            u"摘要按“问题—方法—数据—指标—局限”五句压缩，删除空泛背景。",
            u"方法章用“动机→改动→预期效果”改写创新点，避免“结合了 A 和 B”。",
            u"讨论段解释失败案例（夜间、遮挡），不要重复结果表。",
        ],
        "examples": [
            {
                "before": u"本文结合现有深度学习方法，设计了一套较为完善的校园行人检测系统，具有一定的实际意义。",
                "after": u"针对校园监控中的远距离小目标与门口遮挡，本文在 YOLOv8 检测器上引入尺度感知增强，并与 ByteTrack 级联，形成可输出轨迹热力的分析流水线。",
            },
            {
                "before": u"实验结果表明本文方法效果较好，优于部分传统算法。",
                "after": u"在含 8 个场景的自建校园集上，方法 mAP@0.5 为 86.4%，较 YOLOv5s 基线提升 4.7 个百分点；1080p 输入下可达实时处理。",
            },
        ],
        "model": model_name(model_id),
    }


def demo_abstract(text, requirement, model_id):
    req = requirement or u"本科毕业论文摘要"
    info = _brief(_guess_topic(text, u""), text or u"")
    return {
        "mode": "offline",
        "source": "offline",
        "requirement": req,
        "zh": info["zh"],
        "en": info["en"],
        "keywords_zh": [info["kind"], u"基线对照", u"失败子集"],
        "keywords_en": ["baseline", "failure subset"],
        "model": "",
    }


def demo_refs(raw, standard, model_id):
    standard = standard or u"GB/T 7714—2025 顺序编码制"
    items = [
        u"[1] Redmon J, Farhadi A. YOLOv3: An incremental improvement[PP/OL]. arXiv (2018-04-08)[2026-06-01]. https://arxiv.org/abs/1804.02767.",
        u"[2] Zhang Y, Sun P, Jiang Y, et al. ByteTrack: Multi-object tracking by associating every detection box[C]//European Conference on Computer Vision. Cham: Springer, 2022: 1-21.",
        u"[3] Wojke N, Bewley A, Paulus D. Simple online and realtime tracking with a deep association metric[C]//IEEE International Conference on Image Processing. Piscataway: IEEE, 2017: 3645-3649.",
        u"[4] 王磊. 智慧校园视频监控关键技术研究[D]. 南京: 某大学, 2023.",
        u"[5] GB/T 7714—2025 信息与文献 参考文献著录规则[S].",
    ]
    notes = [
        u"已按 GB/T 7714—2025 顺序编码制重新编号。",
        u"西文个人责任者姓仅首字母大写，名缩写为首字母，缩写名后不加下点。",
        u"arXiv 预印本按 PP/OL 著录。EB 只用于网站、网页，不能再标预印本。",
        u"标准只著录标准编号和标准名称，不写发布机构和出版社。",
    ]
    extra = []
    for line in (raw or "").splitlines():
        line = line.strip()
        if line and not line.startswith("["):
            extra.append(line)
        elif line.startswith("[") and u"YOLOv3" not in line and u"ByteTrack" not in line:
            extra.append(line)
    return {
        "mode": "demo",
        "standard": standard,
        "formatted": "\n".join(items),
        "notes": notes,
        "raw_kept": extra[:12],
        "model": model_name(model_id),
    }


def demo_path(major, skills, interest, text, model_id):
    major = major or u"计算机科学与技术"
    skills = skills or u"Python、PyTorch 入门、OpenCV"
    interest = interest or u"计算机视觉 / 智慧校园"
    return {
        "mode": "demo",
        "profile": {"major": major, "skills": skills, "interest": interest},
        "short": [
            {u"week": u"第 1–4 周", u"item": u"精读 YOLO 与 ByteTrack 原文，复现官方最小 demo，写 2 页阅读笔记（问题、方法、指标、局限）。"},
            {u"week": u"第 5–8 周", u"item": u"在公开行人数据上跑通训练—验证—可视化，学会看 PR 曲线与失败案例。"},
            {u"week": u"第 9–12 周", u"item": u"采集/标注一个小规模校园场景子集，完成基线对比表，形成开题级问题陈述。"},
        ],
        "mid": [
            u"方向一：面向边缘设备的校园行人检测压缩与蒸馏。",
            u"方向二：遮挡场景下的身份保持跟踪与事件检测。",
            u"方向三：隐私保护的本地轨迹分析（不上云原视频）。",
        ],
        "courses": [
            u"补：概率图模型/最优化基础，避免只会调包。",
            u"补：学术英语摘要句式与 GB/T 7714 著录。",
            u"练：每周一页“失败案例分析”，训练讨论章写作。",
        ],
        "model": model_name(model_id),
    }


def demo_submit(guide, text, filename, model_id):
    return {
        "mode": "demo",
        "source": filename or u"论文初稿",
        "guide_digest": (guide or u"（未粘贴规范，按通用本科毕业论文要求对照）")[:280],
        "format": [
            u"摘要独立成页，中英文摘要与关键词对应；英文关键词实词首字母大写。",
            u"正文用宋体小四、1.5 倍行距（以学校模板为准），图题表题编号连续。",
            u"参考文献严格 GB/T 7714—2025 顺序编码制，文内引用与文末编号一一对应。",
        ],
        "focus": [
            u"学位要求通常强调问题来源、工作量与可复现实验，需把自建数据规模写清楚。",
            u"若目标是期刊，需压缩教材式背景，把贡献条目化，并补相关工作的“差异表”。",
            u"讨论章增加威胁效度：标注偏差、场景泛化、隐私伦理。",
        ],
        "structure": [
            u"将“系统实现细节”降为附录或方法小节，避免冲淡研究问题。",
            u"结果与讨论拆分：结果只陈述，讨论才解释。",
            u"结论避免“较好/一定意义”，改为可引用的定量句。",
        ],
        "model": model_name(model_id),
    }


def demo_reviewer(style, text, filename, model_id):
    styles = {
        "gentle": {
            "label": u"温和导师型",
            "overall": u"这是一份方向正确、可继续打磨的本科论文初稿。问题来自真实校园场景，技术路线完整。当前主要问题不是“会不会做”，而是“有没有把贡献说清楚、把实验做完整”。建议按下面三条优先修改，不必推倒重来。",
            "comments": [
                u"摘要可以先写五句话：要解决什么、做了什么、数据是什么、最好成绩、还缺什么。",
                u"创新点请改成可检验的差异，例如“低分框关联使门口场景 ID Switch 下降”。",
                u"参考文献先统一国标，再补 2–3 篇 2023 年后的检测/跟踪工作。",
            ],
            "questions": [
                u"自建数据的标注规范是什么？如何保证类别一致性？",
                u"夜间与强逆光样本占比多少？是否 Stratified 划分？",
            ],
        },
        "strict": {
            "label": u"严格学术型",
            "overall": u"稿件完成度中等。方法描述偏工程堆砌，实验缺少消融与统计显著性，相关工作未覆盖 DETR 类检测器。在当前证据下，不宜声称“系统创新”。需大幅加强对比完整性与威胁效度分析，否则难以达到严谨本科优秀论文或外投会议的标准。",
            "comments": [
                u"贡献必须条目化，并在实验中逐条对应；无法对应的句子删除。",
                u"补全 YOLOv8n / YOLOv8s / RT-DETR 至少一组对照，报告均值±方差。",
                u"跟踪指标不得只用 mAP 间接说明，必须给 IDF1 与 IDS。",
                u"伦理与隐私：人脸与学生身份信息的处理方式必须写明。",
            ],
            "questions": [
                u"请给出与官方 YOLOv8 默认配置的差异清单，否则无法判断贡献归属。",
                u"请说明测试集是否与训练场景空间重叠，是否存在数据泄漏。",
                u"请提供失败案例的量化分布，而不是只展示成功可视化。",
            ],
        },
        "cross": {
            "label": u"交叉学科评审",
            "overall": u"从计算机视觉角度看，流水线合理；从公共管理/校园治理角度看，热力与越界事件的可用性、误报成本与隐私合规几乎未被讨论。建议增加“谁用、何时用、误报怎么办”的一节，否则应用贡献薄弱。同时可与交通行人感知、安防伦理文献对话。",
            "comments": [
                u"补一个最小可用的管理侧评价：值班人员是否减少漏报、误报是否可接受。",
                u"与智能交通行人检测文献对比域差异（相机高度、密度、着装）。",
                u"讨论 GDPR/个人信息保护法视角下的本地部署与脱敏。",
            ],
            "questions": [
                u"轨迹数据保存多久？谁有权限？是否只存点而不存原视频？",
                u"系统如何避免把正常集会误判为异常聚集？",
            ],
        },
    }
    pack = styles.get(style) or styles["gentle"]
    pack = dict(pack)
    pack.update(
        {
            "mode": "demo",
            "style": style,
            "source": filename or u"论文初稿",
            "model": model_name(model_id),
        }
    )
    return pack


def demo_retrospect(records, model_id):
    n = len(records or [])
    return {
        "mode": "demo",
        "count": n,
        "progress": [
            u"已能稳定给出问题背景与技术主线，不再停在空泛“深度学习很重要”。",
            u"实验数字开始进入摘要与结论，具备定量表达意识。",
            u"知道参考文献需要国标，格式问题从“没意识到”变成“待统一”。",
        ],
        "remain": [
            u"创新点仍容易写成模块清单，缺少与指标一一对应。",
            u"讨论章深度不够，失败案例与伦理隐私仍是空白。",
            u"相关工作对 Transformer 检测器与近年跟踪方法覆盖不足。",
        ],
        "priority": [
            {u"level": u"P0", u"item": u"重写摘要与贡献条目，并补消融/对照表。"},
            {u"level": u"P1", u"item": u"统一 GB/T 7714 文献，核对文内引用。"},
            {u"level": u"P2", u"item": u"增加失败案例、夜间场景与隐私处理说明。"},
        ],
        "model": model_name(model_id),
    }


def demo_pipeline(text, filename, model_id):
    ev = demo_evaluate(text, filename, model_id)
    pol = demo_polish(text, filename, model_id)
    refs = demo_refs(text, u"GB/T 7714—2025 顺序编码制", model_id)
    out = demo_outline(_guess_topic(text, filename), text, model_id)
    return {
        "mode": "demo",
        "source": filename or u"论文初稿",
        "steps": [
            {u"name": u"内容评估", u"ok": True},
            {u"name": u"大纲优化", u"ok": True},
            {u"name": u"语言润色", u"ok": True},
            {u"name": u"参考文献整理", u"ok": True},
            {u"name": u"生成完整优化报告", u"ok": True},
        ],
        "evaluate": ev,
        "outline": out,
        "polish": pol,
        "refs": refs,
        "model": model_name(model_id),
    }


def demo_chat(scene, question, model_id, topic=u"", text=u""):
    q = question or text or u""
    info = _brief(topic or q, q + u"\n" + (text or u""))
    lines = [c["title"] + u"：" + c["points"] for c in info["chapters"]]
    qs = [item["q"] for item in info["questions"]]
    body = (
        u"【离线推断】按「%s」来写，类型是%s。\n\n%s\n\n%s\n\n%s\n\n%s"
        % (topic or (q[:36] or info["kind"]), info["kind"], info["problem"], info["method"], info["metric"], u"\n".join(lines))
    )
    if u"大纲" in q:
        body = u"【离线推断】大纲按「%s」展开。\n\n%s\n\n研究问题：\n%s" % (info["kind"], u"\n\n".join(lines), u"\n".join(qs))
    elif u"摘要" in q:
        body = u"【离线推断】摘要只写表里已有的事实。\n\n%s\n\n%s" % (info["zh"], info["en"])
    elif u"文献" in q:
        body = u"【离线推断】文献按技术线，不要按年份。\n\n%s\n\n%s" % (info["problem"], info["method"])
    elif u"答辩" in q:
        body = u"【离线推断】答辩先回答这三问，每问约 40 秒。\n\n%s\n\n%s" % (u"\n".join(qs), info["metric"])
    return {
        "mode": "offline",
        "source": "offline",
        "reply": body,
        "model": "",
    }


def _as_lines(value):
    if value is None:
        return []
    if isinstance(value, list):
        lines = []
        for item in value:
            lines.extend(_as_lines(item))
        return [x for x in lines if x]
    if isinstance(value, dict):
        for key in ("description", "text", "content", "point", "detail", "reason", "item", "comment", u"内容", u"说明"):
            item = value.get(key)
            if isinstance(item, str) and item.strip():
                return [item.strip()]
        lines = []
        for key, item in value.items():
            if isinstance(item, (dict, list)):
                nested = _as_lines(item)
                lines.append(u"%s：%s" % (key, u"；".join(nested)) if nested else u"%s" % key)
            else:
                text = (u"%s" % item).strip()
                lines.append(u"%s：%s" % (key, text) if text else u"%s" % key)
        return lines
    text = (u"%s" % value).strip()
    return [text] if text else []


def _evaluate_thin(parsed):
    summary = parsed.get("summary") or u""
    items = []
    for key in ("strengths", "weaknesses", "suggestions"):
        items.extend(parsed.get(key) or [])
    if len(summary) < 180:
        return True
    if len(items) < 9:
        return True
    if items and (sum(len(x) for x in items) / float(len(items))) < 36:
        return True
    return False


def _pick(parsed, names):
    for name in names:
        if name in parsed and parsed[name] not in (None, "", [], {}):
            return parsed[name]
    return None


def _normalize_evaluate(parsed):
    score = _pick(parsed, ("score", u"综合评分", u"总分", "overall_score"))
    overlap = _pick(parsed, ("overlap", u"学术规范重合度估计", u"规范重合度", u"重合度"))
    summary = _pick(parsed, ("summary", u"总结", u"总评", u"概述"))
    strengths = _as_lines(_pick(parsed, ("strengths", u"优点", u"优势")))
    weaknesses = _as_lines(_pick(parsed, ("weaknesses", u"不足", u"缺点", u"问题")))
    suggestions = _as_lines(_pick(parsed, ("suggestions", u"改进建议", u"建议")))
    dimensions = _as_lines(_pick(parsed, ("dimensions", u"分项评分", "scores", "subscores")))
    if score is not None:
        parsed["score"] = score
    if overlap is not None:
        parsed["overlap"] = overlap
    if isinstance(summary, (dict, list)):
        summary = u"；".join(_as_lines(summary))
    if summary:
        parsed["summary"] = summary
    if strengths:
        parsed["strengths"] = strengths
    if weaknesses:
        parsed["weaknesses"] = weaknesses
    if suggestions:
        parsed["suggestions"] = suggestions
    dim_names = {
        "originality": u"创新性",
        "methodology": u"方法",
        "method": u"方法",
        "results": u"结果",
        "result": u"结果",
        "discuss": u"讨论",
        "discussion": u"讨论",
        "conclusion": u"结论",
        "literature": u"文献",
        "writing": u"表达",
        "experiment": u"实验",
        "experiments": u"实验",
        "format": u"规范",
        "norm": u"规范",
    }
    if dimensions:
        named = []
        for line in dimensions:
            key, sep, rest = line.partition(u"：")
            named.append((dim_names.get(key.strip().lower(), key) + sep + rest) if sep else line)
        parsed["sections"] = list(parsed.get("sections") or []) + [{u"title": u"分项评分", u"items": named}]
    return parsed


def _try_json(text):
    if not text:
        return None
    text = text.strip()
    m = re.search(r"```json(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except Exception:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                return None
    return None


def run_module(action, payload):
    model_id = payload.get("model") or "deepseek-flash"
    text = payload.get("text") or ""
    filename = payload.get("filename") or ""
    extra = payload.get("extra") or {}
    history = payload.get("history") or []

    user_map = {
        "chat": _chat_user_text(extra, text, filename),
        "evaluate": u"文件名：%s\n请先阅读下面全文，再给出你自己的评估：\n%s" % (filename, _clip(text, 24000)),
        "outline": u"主题：%s\n文稿：\n%s" % (extra.get("topic") or _guess_topic(text, filename), _clip(text, 6000)),
        "coach": u"章节：%s\n学生作答：%s\n文稿摘录：%s"
        % (extra.get("chapter") or "", extra.get("answer") or "", _clip(text, 4000)),
        "polish": u"文件：%s\n%s" % (filename, _clip(text, 6000)),
        "abstract": u"要求：%s\n正文：\n%s" % (extra.get("requirement") or u"本科毕业论文摘要", _clip(text, 6000)),
        "refs": u"标准：%s\n条目：\n%s" % (extra.get("standard") or u"GB/T 7714—2025 顺序编码制", _clip(text, 5000)),
        "path": u"专业：%s\n技能：%s\n兴趣：%s\n作业：\n%s"
        % (extra.get("major"), extra.get("skills"), extra.get("interest"), _clip(text, 4000)),
        "submit": u"规范：\n%s\n论文：\n%s" % (_clip(extra.get("guide") or "", 3000), _clip(text, 6000)),
        "reviewer": u"风格：%s\n论文：\n%s" % (extra.get("style") or "gentle", _clip(text, 6000)),
        "retrospect": u"历史记录：\n%s" % json.dumps(extra.get("records") or [], ensure_ascii=False)[:5000],
        "pipeline": u"全流程体检报告。文件：%s\n正文：\n%s" % (filename, _clip(text, 6000)),
        "translate": u"%s\n\n待译段落：\n%s"
        % (
            extra.get("note") or _translate_instruction(text),
            text if filename == "reader-align.txt" else _translate_excerpt(text),
        ),
        "venue": u"根据这篇论文推荐期刊或会议，说明适合原因和投稿前要补的内容。不要向用户索要正文。\n文件：%s\n论文：\n%s"
        % (filename, _clip(text, 6000)),
        "ppt": u"根据这篇论文写约12页答辩PPT大纲和40秒开场讲稿。每页对应论文中的题目、方法或实验。不要复述任务说明。\n文件：%s\n论文：\n%s"
        % (filename, _clip(text, 6000)),
    }
    sys_p = SYSTEM_PROMPTS.get(action) or SYSTEM_PROMPTS["chat"]
    if action == "translate" and filename == "reader-align.txt":
        sys_p = u"你是学术翻译。把每个【段N】下面的英文译成通顺中文，并原样保留【段N】编号。专名、公式、指标和参考文献作者名保持原样。不要写说明，不要合并段落。"
    user = user_map.get(action) or (
        u"主题：%s\n文件：%s\n附加：%s\n正文：\n%s"
        % (
            extra.get("topic") or _guess_topic(text, filename),
            filename,
            json.dumps(extra, ensure_ascii=False)[:1500],
            _clip(text),
        )
    )
    llm_text, demo = call_llm(
        model_id,
        sys_p,
        user,
        history if action == "chat" else None,
        6000 if action == "translate" and filename == "reader-align.txt" else (2800 if action == "translate" else None),
    )
    if action == "translate" and llm_text and not demo and _translation_missed(text, llm_text):
        again, again_demo = call_llm(
            model_id,
            sys_p,
            u"上一次没有翻译，只是复述了原文。%s\n\n待译段落：\n%s"
            % (
                extra.get("note") or _translate_instruction(text),
                text if filename == "reader-align.txt" else _translate_excerpt(text),
            ),
            None,
            6000 if filename == "reader-align.txt" else 2800,
        )
        if again and not again_demo:
            llm_text = again

    fallbacks = {
        "chat": lambda: {"mode": "offline", "source": "offline", "reply": u"在线模型这次没有返回结果，请再问一次。", "model": ""},
        "evaluate": lambda: demo_evaluate(text, filename, model_id),
        "outline": lambda: demo_outline(extra.get("topic"), text, model_id),
        "coach": lambda: demo_coach(extra.get("chapter"), extra.get("answer"), model_id, extra.get("topic") or "", text),
        "polish": lambda: demo_polish(text, filename, model_id),
        "abstract": lambda: demo_abstract(text, extra.get("requirement"), model_id),
        "refs": lambda: demo_refs(text, extra.get("standard"), model_id),
        "path": lambda: demo_path(extra.get("major"), extra.get("skills"), extra.get("interest"), text, model_id),
        "submit": lambda: demo_submit(extra.get("guide"), text, filename, model_id),
        "reviewer": lambda: demo_reviewer(extra.get("style") or "gentle", text, filename, model_id),
        "retrospect": lambda: demo_retrospect(extra.get("records") or [], model_id),
        "pipeline": lambda: demo_pipeline(text, filename, model_id),
    }

    def extra_fb():
        packed = extra_demos(
            action,
            text,
            filename,
            extra,
            model_id,
            model_name,
            extra.get("topic") or _guess_topic(text, filename),
        )
        if packed:
            return packed
        return demo_chat(extra.get("scene") or "writing", extra.get("question") or text, model_id)

    fb = fallbacks.get(action) or extra_fb
    if action not in fallbacks:
        fb = extra_fb
    if demo or not llm_text:
        data = fb()
        data["demo"] = True
        return data

    parsed = _try_json(llm_text)
    if parsed and isinstance(parsed, dict):
        parsed["demo"] = False
        parsed["model"] = model_name(model_id)
        parsed["raw"] = llm_text
        topic = extra.get("topic") or _guess_topic(text, filename)
        if action == "outline":
            chapters = parsed.get("chapters") or []
            bodies = []
            for c in chapters:
                if isinstance(c, dict):
                    body = c.get("points") or c.get("content") or c.get("summary") or u""
                    if not c.get("points"):
                        c["points"] = body
                    bodies.append(body)
                else:
                    bodies.append(u"%s" % c)
            if not parsed.get("questions") and parsed.get("research_questions"):
                parsed["questions"] = [
                    {u"q": q} if not isinstance(q, dict) else q
                    for q in parsed.get("research_questions") or []
                ]
            thin = sum(len(b) for b in bodies) < 220 or not any(u"。" in b for b in bodies)
            if thin:
                info = demo_outline(topic, text, model_id)
                parsed["sections"] = [{u"title": u"离线推断", u"p": u"上面是模型给出的章名。下面按「%s」把每一章写成可以接着写的段落。" % topic}]
                parsed["sections"].extend([{u"title": c["title"], u"p": c["points"]} for c in info["chapters"]])
        if action == "evaluate":
            _normalize_evaluate(parsed)
            detail, detail_demo = call_llm(
                model_id,
                u"你是论文评审。先阅读全文，自己判断这篇文稿的问题、方法、实验和写作，再写出你的评阅。评阅要针对这篇正文，文稿没有的实验数字不要编。",
                u"文件名：%s\n请阅读下面全文并写出评阅：\n%s" % (filename, _clip(text, 24000)),
            )
            if detail and not detail_demo:
                parsed["sections"] = list(parsed.get("sections") or []) + [{u"title": u"详细评阅", u"pre": detail}]
        return parsed

    packed = {
        "demo": False,
        "mode": "online",
        "model": model_name(model_id),
        "llm_text": llm_text,
    }
    topic = extra.get("topic") or _guess_topic(text, filename)
    if action == "chat":
        packed["reply"] = llm_text
    else:
        packed["sections"] = [{u"title": u"模型输出", u"pre": llm_text}]
        if action == "outline" and len(llm_text) < 220:
            info = demo_outline(topic, text, model_id)
            packed["sections"].append({u"title": u"离线推断", u"p": u"模型回复过短。下面按「%s」展开。" % topic})
            packed["sections"].extend([{u"title": c["title"], u"p": c["points"]} for c in info["chapters"]])
    return packed
