(function () {
  "use strict";
  window.LX_SCENE = "writing";
  window.LX_STYLE = "gentle";
  var files = {};
  var last = {};
  var chat = [];

  function $(id) { return document.getElementById(id); }
  function toast(msg) {
    var el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.style.display = "block";
    setTimeout(function () { el.style.display = "none"; }, 2400);
  }
  function loading(on, text) {
    var ov = $("overlay");
    if (!ov) return;
    ov.classList.toggle("show", !!on);
    if ($("overlayText")) $("overlayText").textContent = text || "生成中…";
  }
  function plain(v) {
    if (v == null) return "";
    if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return String(v);
    if (Object.prototype.toString.call(v) === "[object Array]") {
      return v.map(plain).filter(Boolean).join("；");
    }
    if (typeof v === "object") {
      return Object.keys(v).map(function (k) {
        var child = plain(v[k]);
        return child ? (k + "：" + child) : k;
      }).join("；");
    }
    return String(v);
  }
  function esc(s) {
    return plain(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function modelId() {
    var s = $("modelSelect");
    return (s && s.value) || "deepseek-flash";
  }
  function isStaticHost() {
    var h = location.hostname || "";
    return location.protocol === "file:" || /github\.io$/i.test(h);
  }
  // GitHub Pages 不能直连智谱（CORS）。走公网 Flask API（隧道），密钥在服务端，评委免填。
  var PUBLIC_API_BASE = (window.LX_API_BASE || "").replace(/\/$/, "");
  window.PUBLIC_API_BASE = PUBLIC_API_BASE;
  var _apiBaseReady = null;
  function apiBase() {
    if (!isStaticHost()) return "";
    return PUBLIC_API_BASE;
  }
  function ensureApiBase() {
    if (!isStaticHost()) return Promise.resolve("");
    // 直接打已配置地址，不再先 /api/health 多等一轮
    if (_apiBaseReady) return _apiBaseReady;
    _apiBaseReady = Promise.resolve(PUBLIC_API_BASE);
    return _apiBaseReady;
  }
  // 页面一打开就预热隧道，减少第一次点击的等待
  // 不预热任何外部地址：没有配置代理时不发无效请求
  // 密钥不进公开仓库：只读本机 localStorage；服务端用 .env / Worker Secret
  var BUILTIN_KEYS = { zhipu: "", groq: "" };
  var LIVE_MODELS = {
    "deepseek-flash": { api: "deepseek-flash", thinking: true, provider: "deepseek" },
    "glm-4-flash": { api: "glm-4-flash", thinking: false, provider: "zhipu" },
    "glm-4-flash-250414": { api: "glm-4-flash-250414", thinking: false, provider: "zhipu" },
    "glm-4.7-flash": { api: "glm-4.7-flash", thinking: true, provider: "zhipu" },
    "glm-4.5-flash": { api: "glm-4.5-flash", thinking: true, provider: "zhipu" },
    "glm-z1-flash": { api: "glm-z1-flash", thinking: true, provider: "zhipu" },
    "qwen25-7b": { api: "Qwen/Qwen2.5-7B-Instruct", thinking: false, provider: "silicon" },
    "qwen35-4b": { api: "Qwen/Qwen3.5-4B", thinking: true, provider: "silicon" },
    "groq-qwen38": { api: "qwen/qwen3.8-27b", thinking: false, provider: "groq" },
    "groq-gpt120": { api: "openai/gpt-oss-120b", thinking: false, provider: "groq" }
  };
  var LIVE_URLS = {
    deepseek: "https://api.deepseek.com/chat/completions",
    zhipu: "https://open.bigmodel.cn/api/paas/v4/chat/completions",
    silicon: "https://api.siliconflow.cn/v1/chat/completions",
    groq: "https://api.groq.com/openai/v1/chat/completions"
  };
  function zhipuKey() {
    var box = $("zhipuKey");
    return ((box && box.value) || localStorage.getItem("lx.zhipu") || BUILTIN_KEYS.zhipu || "").trim();
  }
  function siliconKey() {
    var box = $("siliconKey");
    return ((box && box.value) || localStorage.getItem("lx.silicon") || "").trim();
  }
  function groqKey() {
    return (localStorage.getItem("lx.groq") || BUILTIN_KEYS.groq || "").trim();
  }
  function currentSpec() {
    return LIVE_MODELS[modelId()] || LIVE_MODELS["deepseek-flash"];
  }
  function keyFor(spec) {
    if (spec.provider === "silicon") return siliconKey();
    if (spec.provider === "groq") return groqKey();
    if (spec.provider === "deepseek") return (localStorage.getItem("lx.deepseek") || "").trim();
    return zhipuKey();
  }
  function stripThink(text) {
    return String(text || "").replace(/<think>[\s\S]*?<\/think>/g, "").trim();
  }
  function liveAsk(action, extra, text, filename) {
    extra = extra || {};
    if (action === "chat") {
      var hist = extra.history || [];
      var lines = [];
      for (var i = 0; i < hist.length; i++) {
        lines.push((hist[i].role === "user" ? "用户：" : "助手：") + hist[i].content);
      }
      var prior = lines.length ? ("此前对话：\n" + lines.join("\n") + "\n\n") : "";
      var paper = "";
      if (text) {
        var body = String(text);
        if (body.length > 5000) body = body.slice(0, 5000) + "\n…（后文已截断）";
        paper = "\n用户上传了文稿《" + (filename || "文稿") + "》。只有当前问题与这篇文稿有关时才使用下面正文：\n" + body + "\n";
      }
      return prior + "请先看清用户这一句在问什么，再直接回答这个问题。用户问身份、常识、计算或其他话题时，按问题本身回答，不要改写成论文评阅。" + paper + "\n用户问题：" + (extra.question || "");
    }
    if (action === "refs") {
      var std = extra.standard || "GB/T 7714—2025 顺序编码制";
      return "按" + std + "整理下面的参考文献。现行国家标准是 GB/T 7714—2025，不要按 GB/T 7714—2015。西文个人责任者姓在前，姓只首字母大写，名缩写为首字母且不加下点。arXiv 等预印本用[PP/OL]，不要标成[EB/OL]；EB 只用于网站、网页。标准文献写成“标准编号 标准名称[S]”，不写发布机构和出版社。缺卷期、页码或学位论文保存单位时，在校验说明里点出。\n待整理条目：\n" + (text || "");
    }
    if (action === "venue") {
      return "根据下面这篇论文，推荐可以投稿的期刊或会议。每条写明名称、为什么适合这篇论文、现在还缺什么。只写建议，不要复述任务说明。\n文件名：" + (filename || "") + "\n论文正文：\n" + (text || "");
    }
    if (action === "ppt") {
      return "根据下面这篇论文，写答辩 PPT 大纲，大约 12 页。每一页给出标题、这一页要讲的一句、对应论文里的哪一部分。再写一段 40 秒开场讲稿。题目、方法和实验必须来自论文。只写大纲和讲稿。\n文件名：" + (filename || "") + "\n论文正文：\n" + (text || "");
    }
    var ask = "请完成功能「" + action + "」。只输出结果，不要复述任务说明。";
    if (filename) ask += "\n文件名：" + filename;
    if (text) ask += "\n正文：\n" + text;
    return ask;
  }
  function callLive(action, extra, text, filename) {
    var spec = currentSpec();
    var body = {
      model: spec.api,
      temperature: 0.4,
      max_tokens: 2400,
      messages: [
        { role: "system", content: "你是论小研，面向本科生与研究生的科研论文写作助手。用中文给出可执行的结果，紧扣用户原文，不要空泛套话。" },
        { role: "user", content: liveAsk(action, extra, text, filename) }
      ]
    };
    if (spec.provider === "deepseek") body.thinking = { type: spec.thinking ? "enabled" : "disabled" };
    if (spec.thinking && spec.provider === "zhipu") body.thinking = { type: "enabled" };
    if (spec.thinking && spec.provider === "silicon") body.enable_thinking = true;
    // Pages 走同源公网代理，避免浏览器直连智谱被 CORS 拦截
    var liveUrl = (isStaticHost() && PUBLIC_API_BASE) ? (PUBLIC_API_BASE + "/api/llm") : LIVE_URLS[spec.provider];
    var headers = { "Content-Type": "application/json" };
    if (isStaticHost() && PUBLIC_API_BASE) headers["X-Pinggy-No-Screen"] = "1";
    if (!isStaticHost() || !PUBLIC_API_BASE) {
      headers.Authorization = "Bearer " + keyFor(spec);
    }
    return fetch(liveUrl, {
      method: "POST",
      headers: headers,
      body: JSON.stringify(body)
    }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); }).then(function (pack) {
      if (!pack.ok) {
        var err = (pack.data && pack.data.error && pack.data.error.message) || "模型请求失败";
        throw new Error(err);
      }
      var msg = pack.data.choices[0].message || {};
      var content = stripThink(msg.content || "");
      var name = ($("modelSelect") && $("modelSelect").options[$("modelSelect").selectedIndex].text) || spec.api;
      if (action === "chat") {
        return { ok: true, demo: false, mode: "online", model: name, reply: content };
      }
      return { ok: true, demo: false, mode: "online", model: name, llm_text: content, sections: [{ title: "模型输出", pre: content }] };
    });
  }
  function localResult(action, extra, text, filename) {
    if (typeof window.LX_LOCAL_RUN === "function") {
      return window.LX_LOCAL_RUN(action, extra, text, filename);
    }
    return { ok: true, reply: "已生成。", sections: [{ title: "结果", p: "已生成。" }] };
  }
  function api(action, extra, text, filename) {
    loading(true);
    function runOnBase(base) {
      var headers = { "Content-Type": "application/json" };
      if (base) headers["X-Pinggy-No-Screen"] = "1";
      return fetch((base || "") + "/api/run", {
        method: "POST",
        headers: headers,
        body: JSON.stringify({
          action: action,
          model: modelId(),
          text: text || "",
          filename: filename || "",
          extra: extra || {}
        })
      }).then(function (r) { return r.json(); }).then(function (d) {
        if (!d || d.ok === false) throw new Error((d && d.error) || "失败");
        // 服务端若掉进演示，当作失败，让评委侧再试直连/本地完整包
        if (isStaticHost() && d.demo === true) throw new Error("upstream-demo");
        return d;
      });
    }
    // 本地 Flask，或 Pages 上的公网 API，密钥在服务端
    if (!isStaticHost()) {
      return runOnBase("").then(function (d) {
        loading(false);
        return d;
      }).catch(function () {
        loading(false);
        return localResult(action, extra, text, filename);
      });
    }
    return ensureApiBase().then(function (base) {
      return runOnBase(base).then(function (d) {
        loading(false);
        return d;
      }).catch(function () {
        var spec = currentSpec();
        if (keyFor(spec)) {
          return callLive(action, extra, text, filename).then(function (d) {
            loading(false);
            return d;
          }).catch(function () {
            loading(false);
            toast("在线模型暂时连不上，已用完整本地结果");
            return localResult(action, extra, text, filename);
          });
        }
        loading(false);
        toast("在线模型暂时连不上，已用完整本地结果");
        return localResult(action, extra, text, filename);
      });
    });
  }
  function fileOf(key) { return files[key] || {}; }

  window.loadDemo = function (key) {
    function apply(d) {
      files[key] = { name: d.filename, text: d.text };
      var lab = $(key + "FileLabel") || $("pipeFileLabel");
      if (lab) lab.textContent = "来源文件：" + d.filename;
      toast("已载入演示用例《" + d.filename + "》");
      return d;
    }
    if (isStaticHost() && window.LX_DEMO) return Promise.resolve(apply(window.LX_DEMO));
    return fetch("/api/demo-thesis").then(function (r) { return r.json(); }).then(apply).catch(function () {
      return apply(window.LX_DEMO || { filename: "演示文稿.txt", text: "演示文稿" });
    });
  };

  function originBadge(d) {
    var offline = !d || d.demo || d.mode === "demo" || d.mode === "offline" || d.mode === "pages";
    var label = offline ? "离线推断" : "模型生成";
    var cls = offline ? "offline" : "model";
    return "<p><span class='src-badge " + cls + "'>" + label + "</span></p>";
  }
  function sectionsHtml(d) {
    if (!d) return "";
    var badge = originBadge(d);
    if (d.reply) return badge + "<div class='pre'>" + esc(d.reply) + "</div>";
    var html = "";
    function linesOf(v) {
      if (v == null || v === "") return [];
      if (Object.prototype.toString.call(v) === "[object Array]") {
        var out = [];
        for (var i = 0; i < v.length; i++) out = out.concat(linesOf(v[i]));
        return out;
      }
      if (typeof v === "object") {
        var keys = Object.keys(v);
        var rows = [];
        for (var j = 0; j < keys.length; j++) {
          var child = linesOf(v[keys[j]]);
          rows.push(child.length ? (keys[j] + "：" + child.join("；")) : keys[j]);
        }
        return rows;
      }
      return [String(v)];
    }
    function listHtml(title, v) {
      var rows = linesOf(v);
      if (!rows.length) return "";
      return title + "<ul>" + rows.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    }
    if (d.score != null && d.score !== "") {
      var overlap = "";
      if (d.overlap != null && d.overlap !== "") {
        var ov = String(d.overlap);
        overlap = " · 规范重合度 " + esc(ov) + ((/%|％/.test(ov)) ? "" : "%");
      }
      html += "<h3>综合评分 " + esc(d.score) + overlap + "</h3>";
    }
    if (d.summary) html += "<p>" + esc(typeof d.summary === "string" ? d.summary : linesOf(d.summary).join("；")) + "</p>";
    html += listHtml("优点", d.strengths);
    html += listHtml("不足", d.weaknesses);
    html += listHtml("建议", d.suggestions);
    if (d.chapters) html += "<h4>章节大纲</h4><ul>" + d.chapters.map(function (c) { return "<li><b>" + esc(c.title) + "</b> " + esc(c.points) + "</li>"; }).join("") + "</ul>";
    if (d.papers) html += "<h4>核心文献</h4><ul>" + d.papers.map(function (p) { return "<li>" + esc(p.title) + " · " + esc(p.meta) + "</li>"; }).join("") + "</ul>";
    if (d.questions && d.questions[0] && d.questions[0].q) {
      html += "<h4>研究问题</h4><ul>" + d.questions.map(function (q) { return "<li>" + esc(q.q) + "</li>"; }).join("") + "</ul>";
    } else if (d.questions && typeof d.questions[0] === "string") {
      html += "<h4>问题</h4><ul>" + d.questions.map(function (q) { return "<li>" + esc(q) + "</li>"; }).join("") + "</ul>";
    }
    if (d.prompt) html += "<p><b>引导题</b> " + esc(d.prompt) + "</p>";
    if (d.reference) html += "<h4>参考表述</h4><p>" + esc(d.reference) + "</p>";
    if (d.rewrite) html += "<h4>改写建议</h4><p>" + esc(d.rewrite) + "</p>";
    if (d.zh) html += "<h4>中文摘要</h4><p>" + esc(d.zh) + "</p><h4>英文摘要</h4><p>" + esc(d.en) + "</p><p>" + esc((d.keywords_zh || []).join("；")) + "</p>";
    if (d.formatted) html += "<div class='pre' id='refsText'>" + esc(d.formatted) + "</div>";
    if (d.logic) html += "<p>" + esc(d.logic) + "</p>";
    if (d.highlights) html += "<ul>" + d.highlights.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    if (d.directions) html += "<ul>" + d.directions.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    if (d.examples) {
      html += d.examples.map(function (e) {
        return "<div class='example'><div><b>原文</b><br>" + esc(e.before) + "</div><div><b>改写</b><br>" + esc(e.after) + "</div></div>";
      }).join("");
    }
    if (d.short) html += "<ul>" + d.short.map(function (x) { return "<li><b>" + esc(x.week) + "</b> " + esc(x.item) + "</li>"; }).join("") + "</ul>";
    if (d.mid) html += "<ul>" + d.mid.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    if (d.format) html += "<h4>格式</h4><ul>" + d.format.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    if (d.focus) html += "<h4>侧重</h4><ul>" + d.focus.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    if (d.structure) html += "<h4>结构</h4><ul>" + d.structure.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    if (d.overall) html += "<p>" + esc(d.overall) + "</p>";
    if (d.comments) html += "<ul>" + d.comments.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    if (d.progress) html += "<h4>进步点</h4><ul>" + d.progress.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    if (d.remain) html += "<h4>遗留问题</h4><ul>" + d.remain.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
    if (d.priority) html += "<ul>" + d.priority.map(function (x) { return "<li>" + esc(x.level) + " " + esc(x.item) + "</li>"; }).join("") + "</ul>";
    if (d.evaluate) html += "<h3>评估</h3>" + sectionsHtml(d.evaluate);
    if (d.outline) html += "<h3>大纲</h3>" + sectionsHtml(d.outline);
    if (d.polish) html += "<h3>润色</h3>" + sectionsHtml(d.polish);
    if (d.refs) html += "<h3>文献</h3>" + sectionsHtml(d.refs);
    if (d.sections) {
      d.sections.forEach(function (s) {
        html += "<h4>" + esc(s.title || "") + "</h4>";
        if (s.p) html += "<p>" + esc(s.p).replace(/\n/g, "<br>") + "</p>";
        if (s.pre) html += "<div class='pre'>" + esc(s.pre) + "</div>";
        if (s.items) html += "<ul>" + s.items.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
        if (s.pairs) {
          html += s.pairs.map(function (e) {
            return "<div class='example'><div><b>原文</b><br>" + esc(e.before) + "</div><div><b>改写</b><br>" + esc(e.after) + "</div></div>";
          }).join("");
        }
      });
    }
    if (!html && (d.llm_text || d.raw)) html = "<div class='pre'>" + esc(d.llm_text || d.raw) + "</div>";
    return badge + (html || "<p>已生成。</p>");
  }

  function extraOf(key) {
    var extra = { scene: window.LX_SCENE, style: window.LX_STYLE || "gentle" };
    if (key === "outline" && $("outlineTopic")) extra.topic = $("outlineTopic").value;
    if (key === "abstract" && $("absReq")) extra.requirement = $("absReq").value;
    if (key === "refs" && $("refStd")) extra.standard = $("refStd").value;
    if (key === "path") {
      extra.major = $("pathMajor") && $("pathMajor").value;
      extra.skills = $("pathSkills") && $("pathSkills").value;
      extra.interest = $("pathInterest") && $("pathInterest").value;
    }
    if (key === "submit" && $("subGuide")) extra.guide = $("subGuide").value;
    if (key === "topic" && $("topicName")) extra.topic = $("topicName").value;
    if (key === "proposal" && $("propTopic")) extra.topic = $("propTopic").value;
    if (key === "expand" && $("expandChap")) extra.chapter = $("expandChap").value;
    if (key === "rewrite" && $("rewriteSrc")) extra.src = $("rewriteSrc").value;
    if (key === "translate" && $("transSrc")) extra.src = $("transSrc").value;
    if (key === "coach" && $("coachAns")) extra.answer = $("coachAns").value;
    if (key === "reviewer") extra.style = window.LX_STYLE || "gentle";
    return extra;
  }
  function paperText(key) { return (fileOf(key).text) || ""; }
  function fieldText(id) {
    var el = $(id);
    return el && el.value ? el.value.trim() : "";
  }
  function withPaper(paper, label, note) {
    var body = paper ? paper.slice(0, 8000) : "";
    if (body && note) return "论文正文：\n" + body + "\n\n" + label + "：\n" + note;
    return note || body;
  }
  function textOf(key) {
    var paper = paperText(key);
    if (key === "refs") return fieldText("refRaw") || paper;
    if (key === "rewrite") return withPaper(paper, "优先改写这一段", fieldText("rewriteSrc"));
    if (key === "translate") return withPaper(paper, "优先翻译这一段", fieldText("transSrc"));
    if (key === "rebuttal") return withPaper(paper, "审稿意见", fieldText("rebRaw"));
    if (key === "weekly") return withPaper(paper, "本周进展", fieldText("weekNote"));
    if (key === "diff") return withPaper(paper, "另一稿或修改说明", fieldText("diffNote"));
    if (key === "coach" && fieldText("coachAns")) return fieldText("coachAns");
    return paper;
  }

  window.api = api;
  window.runTool = function (key) {
    var f = fileOf(key);
    var text = textOf(key);
    var need = { evaluate: 1, polish: 1, abstract: 1, submit: 1, reviewer: 1 };
    if ((key === "venue" || key === "ppt") && !text) {
      toast("请先上传论文，再生成");
      return;
    }
    var start = function () {
      var box = $(key + "Out");
      if (key === "evaluate" && !isStaticHost() && box) {
        return streamInto("/api/evaluate-stream", {
          action: "evaluate",
          model: modelId(),
          text: textOf(key),
          filename: fileOf(key).name || "",
          extra: extraOf(key)
        }, box, renderReview).then(function (text) {
          if (!text) throw new Error("empty");
          toast("已生成");
        }).catch(function () {
          return api(key, extraOf(key), textOf(key), fileOf(key).name).then(function (d) {
            last[key] = d;
            box.innerHTML = sectionsHtml(d);
            toast("已生成");
          });
        });
      }
      return api(key, extraOf(key), textOf(key), fileOf(key).name).then(function (d) {
        last[key] = d;
        if (box) box.innerHTML = sectionsHtml(d);
        toast("已生成");
      });
    };
    if (need[key] && !text && !(f && f.text)) {
      return window.loadDemo(key).then(function () { text = textOf(key); return start(); });
    }
    return start();
  };

  window.runPipe = function () {
    var go = function () {
      api("pipeline", {}, fileOf("pipeline").text, fileOf("pipeline").name).then(function (d) {
        last.pipeline = d;
        $("pipeResult").innerHTML = "<div class='card report'>" + sectionsHtml(d) + "</div>";
      });
    };
    if (!(fileOf("pipeline").text)) window.loadDemo("pipeline").then(go);
    else go();
  };

  window.ask = function (q) { sendChat(q); };
  function drawChat() {
    var log = $("chatLog");
    if (!log) return;
    log.innerHTML = chat.map(function (m) {
      return "<div class='bubble " + m.role + "'>" + esc(m.content) + "</div>";
    }).join("") || "<p style='color:var(--muted)'>还没有对话。</p>";
    log.scrollTop = log.scrollHeight;
  }
  window.sendChat = function (preset) {
    var input = $("chatInput");
    var q = preset || (input && input.value.trim());
    if (!q) return;
    if (input && !preset) input.value = "";
    chat.push({ role: "user", content: q });
    var bot = { role: "bot", content: "" };
    chat.push(bot);
    drawChat();
    var prior = chat.slice(0, -2).slice(-6).map(function (m) {
      var content = m.content || "";
      if (m.role !== "user") {
        var cut = content.indexOf("【回答】");
        content = cut >= 0 ? content.slice(cut + 4).trim() : content.replace(/【思考】[\s\S]*$/, "").trim();
      }
      return { role: m.role, content: content };
    });
    var paper = fileOf("chat");
    var payload = {
      action: "chat",
      model: modelId(),
      text: paper.text || "",
      filename: paper.name || "",
      extra: { scene: window.LX_SCENE || "writing", question: q, history: prior }
    };
    function finishFallback() {
      return api("chat", payload.extra, payload.text, payload.filename).then(function (d) {
        bot.content = d.reply || d.llm_text || "已回复";
        drawChat();
      });
    }
    if (isStaticHost()) {
      chat.pop();
      api("chat", payload.extra, payload.text, payload.filename).then(function (d) {
        chat.push({ role: "bot", content: d.reply || d.llm_text || "已回复" });
        drawChat();
      });
      return;
    }
    fetch("/api/chat-stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    }).then(function (r) {
      if (!r.ok || !r.body) throw new Error("stream failed");
      var reader = r.body.getReader();
      var decoder = new TextDecoder("utf-8");
      function pump() {
        return reader.read().then(function (part) {
          if (part.done) return;
          bot.content += decoder.decode(part.value, { stream: true });
          drawChat();
          return pump();
        });
      }
      return pump();
    }).then(function () {
      if (!bot.content) return finishFallback();
    }).catch(function () {
      return finishFallback();
    });
  };

  function formatReview(text) {
    var lines = esc(String(text || "").replace(/\s*(#{1,4}\s+)/g, "\n\n$1")).split(/\n/);
    var out = [];
    var para = [];
    function flush() {
      if (!para.length) return;
      out.push("<p>" + para.join("<br>") + "</p>");
      para = [];
    }
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].trim();
      var head = line.match(/^#{1,4}\s*(.+)$/);
      var next = i + 1 < lines.length ? lines[i + 1].trim() : "";
      var shortTitle = line.length <= 12 && !/[。！？；，,]/.test(line) && (!next || /^(选题|结构|方法|实验|写作|建议|总结)/.test(line));
      if (head || shortTitle) {
        flush();
        out.push("<h4>" + (head ? head[1] : line) + "</h4>");
        continue;
      }
      if (!line) {
        flush();
        continue;
      }
      if (/^(\d+[\.、]|[-*])\s+/.test(line)) {
        flush();
        out.push("<p>" + line + "</p>");
        continue;
      }
      para.push(line);
    }
    flush();
    return out.join("");
  }
  function renderReview(text) {
    var raw = String(text || "");
    var answerAt = raw.indexOf("【回答】");
    var thinkAt = raw.indexOf("【思考】");
    var think = "";
    var answer = raw;
    if (answerAt >= 0) {
      think = raw.slice(thinkAt >= 0 ? thinkAt + 4 : 0, answerAt).trim();
      answer = raw.slice(answerAt + 4).trim();
    } else if (thinkAt >= 0) {
      think = raw.slice(thinkAt + 4).trim();
      answer = "";
    }
    var html = "";
    if (think) html += "<div class='thinkbox'><b>思考</b>" + esc(think) + "</div>";
    if (answer) html += "<div class='answerbox'>" + formatReview(answer) + "</div>";
    return html;
  }
  function streamInto(url, payload, box, render) {
    box.textContent = "";
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    }).then(function (r) {
      if (!r.ok || !r.body) throw new Error("stream failed");
      var reader = r.body.getReader();
      var decoder = new TextDecoder("utf-8");
      var text = "";
      function pump() {
        return reader.read().then(function (part) {
          if (part.done) return text;
          text += decoder.decode(part.value, { stream: true });
          if (render) box.innerHTML = render(text);
          else box.textContent = text;
          return pump();
        });
      }
      return pump();
    });
  }
  window.exportChat = function () {
    var t = chat.map(function (m) { return (m.role === "user" ? "我：" : "论小研：") + m.content; }).join("\n\n");
    if (!t) { toast("暂无对话"); return; }
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([t], { type: "text/plain;charset=utf-8" }));
    a.download = "论小研-对话记录.txt";
    a.click();
  };
  window.copyOut = function (key) {
    var d = last[key];
    var t = (d && d.formatted) || "";
    if (!t) { toast("暂无内容"); return; }
    if (navigator.clipboard) navigator.clipboard.writeText(t).then(function () { toast("已复制"); });
  };

  function bindDrops() {
    var zones = document.querySelectorAll(".drop");
    for (var i = 0; i < zones.length; i++) {
      (function (zone) {
        var input = zone.querySelector("input[type=file]");
        if (!input) return;
        var key = zone.getAttribute("data-key") || (zone.id === "pipeDrop" ? "pipeline" : "file");
        function handle(file) {
          if (!file) return;
          var fd = new FormData();
          fd.append("file", file);
          loading(true, "解析文档…");
          var finish = function (name, text) {
            loading(false);
            files[key] = { name: name, text: text };
            var lab = $(key + "FileLabel") || zone.parentNode.querySelector(".filelab");
            if (lab) lab.textContent = "来源文件：" + name;
            var fill = {
              framework: "fwIdea",
              diagram: "diagIdea"
            };
            var box = fill[key] && $(fill[key]);
            if (box && !box.value.trim()) box.value = String(text || "").replace(/\s+/g, " ").trim().slice(0, 800);
            toast("已解析：" + name);
          };
          if (isStaticHost() || !file.name) {
            if (!window.LX_READ_FILE) {
              loading(false);
              toast("文档解析组件未加载");
              return;
            }
            window.LX_READ_FILE(file).then(function (t) {
              if (!String(t || "").trim()) throw new Error("文档里没有可提取的文字");
              finish(file.name, t);
            }).catch(function (e) {
              loading(false);
              toast(e.message || "解析失败");
            });
            return;
          }
          fetch("/api/parse", { method: "POST", body: fd }).then(function (r) { return r.json(); }).then(function (d) {
            if (!d.ok) throw new Error(d.error || "解析失败");
            finish(d.filename, d.text);
          }).catch(function (e) {
            loading(false);
            toast(e.message || "解析失败");
          });
        }
        zone.addEventListener("click", function (e) {
          if (e.target === input || e.target.tagName === "BUTTON") return;
          input.click();
        });
        input.addEventListener("change", function () { handle(input.files[0]); });
        zone.addEventListener("dragover", function (e) { e.preventDefault(); });
        zone.addEventListener("drop", function (e) { e.preventDefault(); handle(e.dataTransfer.files[0]); });
      })(zones[i]);
    }
  }

  bindDrops();
  var chatFile = $("chatFile");
  if (chatFile) {
    chatFile.addEventListener("change", function () {
      var file = chatFile.files && chatFile.files[0];
      chatFile.value = "";
      if (!file) return;
      loading(true, "解析文档…");
      var finish = function (name, text) {
        loading(false);
        files.chat = { name: name, text: text };
        var lab = $("chatFileLabel");
        if (lab) {
          lab.style.display = "block";
          lab.textContent = name;
        }
        toast("已带上：" + name);
      };
      if (isStaticHost()) {
        if (!window.LX_READ_FILE) {
          loading(false);
          toast("文档解析组件未加载");
          return;
        }
        window.LX_READ_FILE(file).then(function (t) {
          if (!String(t || "").trim()) throw new Error("文档里没有可提取的文字");
          finish(file.name, t);
        }).catch(function (e) {
          loading(false);
          toast(e.message || "解析失败");
        });
        return;
      }
      var fd = new FormData();
      fd.append("file", file);
      fetch("/api/parse", { method: "POST", body: fd }).then(function (r) { return r.json(); }).then(function (d) {
        if (!d.ok) throw new Error(d.error || "解析失败");
        finish(d.filename, d.text);
      }).catch(function (e) {
        loading(false);
        toast(e.message || "解析失败");
      });
    });
  }
  if (typeof setScene === "function") setScene("writing");
  function bindKey(id, storageKey, filled, cleared) {
    var box = $(id);
    if (!box) return;
    box.value = localStorage.getItem(storageKey) || "";
    box.addEventListener("change", function () {
      localStorage.setItem(storageKey, box.value.trim());
      toast(box.value.trim() ? filled : cleared);
    });
  }
  bindKey("zhipuKey", "lx.zhipu", "智谱密钥已保存在这台浏览器", "已清除智谱密钥");
  bindKey("siliconKey", "lx.silicon", "硅基流动密钥已保存在这台浏览器", "已清除硅基流动密钥");
  var sel = $("modelSelect");
  if (sel) {
    sel.addEventListener("change", function () {
      var name = sel.options[sel.selectedIndex].text;
      if ($("modelOk")) $("modelOk").textContent = "已切换到：" + name;
      if ($("speedBadge")) $("speedBadge").textContent = "当前模型：" + name;
    });
  }
  var dark = $("darkBox");
  if (dark) {
    dark.checked = localStorage.getItem("lx.theme") === "dark";
    document.documentElement.setAttribute("data-theme", dark.checked ? "dark" : "light");
    dark.addEventListener("change", function () {
      var mode = dark.checked ? "dark" : "light";
      document.documentElement.setAttribute("data-theme", mode);
      localStorage.setItem("lx.theme", mode);
    });
  }
  var hash = (location.hash || "").replace("#", "");
  if (hash && typeof go === "function") go(hash);
  var inp = $("chatInput");
  if (inp) inp.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { e.preventDefault(); sendChat(); }
  });
})();
