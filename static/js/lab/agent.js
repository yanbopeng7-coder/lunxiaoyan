/**
 * Agent 编排层：Task Planning + 多工具路由 + 思考过程可视化
 * 纯前端可跑完整演示闭环（不依赖公网 LLM）
 */
import { listPapers, ingestText, savePaper, loadDemoPair, findDuplicates } from './library.js';
import { answerQuestion, comparePapers } from './rag.js?v=60';
import { corpusToPapers, buildCitationGraph, generateSurvey, DEMO_CORPUS } from './graph.js';
import { searchArxiv, filterQuality, recommendFromLibrary } from './retrieve.js?v=53';
import { buildOutline, diagramFromIdea, toMermaid } from './writing.js';
import { esc, uid, sleep, sourceBadge } from './core.js';

/** 意图 → 工具链规划 */
export function planTasks(goal, opts = {}) {
  if (opts.auto === false) {
    return [{
      id: 'rag',
      title: '抗幻觉问答',
      tool: 'rag.ask',
      why: '未开启自主规划，只回答当前问题，不展开全流程',
      status: 'pending',
    }];
  }
  const g = String(goal || '').toLowerCase();
  const steps = [];
  const push = (id, title, tool, why) => steps.push({ id, title, tool, why, status: 'pending' });

  if (/去重|v1|v7|attention|入库|解析|pdf|文献库/.test(g)) {
    push('dedup', '文献入库与语义去重', 'library.dedupDemo', '覆盖注意力论文第1版与第7版测例');
  }
  if (/问答|rag|β|beta|bleu|gpu|幻觉|出处|锚点/.test(g)) {
    push('rag', '抗幻觉问答', 'rag.ask', '细粒度事实必须带原文锚点');
  }
  if (/对比|bert|gpt|多文|演进/.test(g)) {
    push('cmp', '多文对比推理', 'rag.compare', '跨文献承袭/差异分析');
  }
  if (/检索|arxiv|推荐|下载|下钻/.test(g)) {
    push('ret', '论文检索与推荐', 'retrieve.search', '调用外部检索工具');
  }
  if (/图谱|pagerank|综述|future|基石/.test(g)) {
    push('graph', '引用图谱与综述', 'graph.survey', '基石论文排序与未来工作');
  }
  if (/写作|框架|大纲|mermaid|架构图|csv|可视化/.test(g)) {
    push('write', '学术写作助手', 'writing.copilot', '无幻觉框架与架构脚本');
  }
  // 默认 / 全流程：补齐六大工具链（避免递归）
  if (/全流程|一键|端到端|闭环|演示|评委/.test(g) || !steps.length) {
    if (!steps.find((s) => s.tool === 'library.dedupDemo')) push('dedup', '文献入库与语义去重', 'library.dedupDemo', '覆盖注意力论文第1版与第7版测例');
    if (!steps.find((s) => s.tool === 'rag.ask')) push('rag', '抗幻觉问答', 'rag.ask', '细粒度事实必须带原文锚点');
    if (!steps.find((s) => s.tool === 'rag.compare')) push('cmp', '多文对比推理', 'rag.compare', '跨文献承袭/差异分析');
    if (!steps.find((s) => s.tool === 'retrieve.search')) push('ret', '论文检索与推荐', 'retrieve.search', '调用外部检索工具');
    if (!steps.find((s) => s.tool === 'graph.survey')) push('graph', '引用图谱与综述', 'graph.survey', '基石论文排序与未来工作');
    if (!steps.find((s) => s.tool === 'writing.copilot')) push('write', '学术写作助手', 'writing.copilot', '无幻觉框架与架构脚本');
  }
  const seen = new Set();
  return steps.filter((s) => (seen.has(s.tool) ? false : (seen.add(s.tool), true)));
}

async function runTool(step, ctx, onThink) {
  const think = async (msg) => {
    onThink && onThink({ stepId: step.id, message: msg, ts: Date.now() });
    await sleep(120);
  };

  switch (step.tool) {
    case 'library.dedupDemo': {
      await think('加载注意力论文第1版与第7版测例文本…');
      const { v1, v7 } = await loadDemoPair();
      const r1 = await ingestText(v1, { filename: '1706.03762v1.txt', source: 'agent' });
      await savePaper(r1.paper);
      await think(`v1 已入库：《${r1.paper.title}》`);
      const papers = await listPapers();
      const r7 = await ingestText(v7, { filename: '1706.03762v7.txt', source: 'agent' });
      const dups = findDuplicates(r7.paper, papers);
      await think(dups.length
        ? `语义指纹 ${((dups[0].simhash || 0) * 100).toFixed(1)}% / 片段重合 ${((dups[0].minhash || 0) * 100).toFixed(1)}%（离线指纹，非模型分）`
        : '未检出重复（将直接入库 v7）');
      if (dups.length) {
        await savePaper(r7.paper); // 演示：保留两者
        const summary = `去重（离线推断）：语义指纹 ${((dups[0].simhash || 0) * 100).toFixed(1)}%，片段重合 ${((dups[0].minhash || 0) * 100).toFixed(1)}%。差异：${(dups[0].diffSummary || []).slice(0, 3).join('；')}`;
        return {
          ok: true,
          mode: 'offline',
          summary,
          html: sourceBadge('offline') + `<p>${esc(summary)}</p><ul>${(dups[0].diffSummary || []).slice(0, 5).map((d) => `<li>${esc(d)}</li>`).join('')}</ul>`,
          data: { dups, v7: r7.paper },
        };
      }
      await savePaper(r7.paper);
      return { ok: true, summary: 'v1/v7 已入库', data: { v7: r7.paper } };
    }
    case 'rag.ask': {
      await think('对本地文献块建立关键词检索索引…');
      let papers = await listPapers();
      if (papers.length < 1) {
        await think('文献库为空，先执行去重入库子任务…');
        await runTool({ id: 'dedup', tool: 'library.dedupDemo' }, ctx, onThink);
        papers = await listPapers();
      }
      const q = ctx.question || 'Adam 的 beta_1 和 beta_2 是多少？训练用了几块 P100？';
      await think(`检索问题：${q}`);
      const res = answerQuestion(papers, q, { topK: 5 });
      await think(res.ok ? `命中 ${res.evidence.length} 条证据，附出处锚点` : '证据不足，拒绝编造');
      const summary = res.answer
        ? res.answer.slice(0, 180)
        : (res.ok ? `命中 ${res.evidence.length} 条原文` : '证据不足');
      return { ok: res.ok, summary, html: res.html, data: res };
    }
    case 'rag.compare': {
      await think('选择库内论文做跨文对比…');
      let papers = await listPapers();
      if (papers.length < 2) {
        const demo = corpusToPapers(DEMO_CORPUS.slice(0, 4));
        for (const p of demo) await savePaper(p);
        papers = await listPapers();
      }
      const ids = papers.slice(0, 4).map((p) => p.id);
      const res = comparePapers(papers, ids);
      await think(`完成 ${ids.length} 篇对比表，结论均挂锚点`);
      return { ok: res.ok, summary: '多文对比完成', html: res.html, data: res };
    }
    case 'retrieve.search': {
      const q = ctx.retrieveQuery || '1706.03762';
      await think(`调用论文检索：检索词=${q}`);
      const res = await searchArxiv(q, { max: 5 });
      const items = filterQuality(res.items);
      await think(res.offline
        ? `实时检索暂时不可用，已用本地样例 ${items.length} 条`
        : `返回 ${items.length} 条，优先标记含 GitHub 的条目`);
      const recs = await recommendFromLibrary(await listPapers());
      const cards = items.slice(0, 5).map((it) => {
        const abs = it.abs || (it.id ? ('https://arxiv.org/abs/' + it.id) : '');
        return `<div class="hit-card"><b>${esc(it.title || '')}</b><div class="muted">${esc(it.authors || '')} · ${esc(it.published || '')} · ${esc(it.cat || '')}</div><p>${esc(it.summary || '')}</p><p>${abs ? `<a href="${esc(abs)}" target="_blank" rel="noopener">arXiv</a> ` : ''}${it.pdf ? `<a href="${esc(it.pdf)}" target="_blank" rel="noopener">PDF</a> ` : ''}${it.github ? `<a href="${esc(it.github)}" target="_blank" rel="noopener">GitHub</a>` : ''}</p></div>`;
      }).join('');
      const liveText = res.offline
        ? '实时检索暂时不可用，下面是本地样例。'
        : (res.source === 'arxiv-link'
          ? '已给出可打开的 arXiv 与 PDF 链接。'
          : ((res.source === 'openalex' || res.source === 'crossref') ? '来自公开学术检索，可打开原文、PDF 或 arXiv。' : '来自 arXiv 接口。'));
      return {
        ok: true,
        summary: `检索 ${items.length} 篇；本地推荐 ${recs.length} 条`,
        html: sourceBadge(res.offline ? 'offline' : 'model') + `<p>${liveText}</p>` + cards,
        data: { items, recs, offline: !!res.offline },
      };
    }
    case 'graph.survey': {
      await think('构建局域引用图并计算基石排序…');
      let papers = await listPapers();
      if (papers.length < 5) {
        for (const p of corpusToPapers(DEMO_CORPUS)) await savePaper(p);
        papers = await listPapers();
      }
      const graph = buildCitationGraph(papers);
      const survey = generateSurvey(graph, papers);
      const top = graph.ranked[0];
      await think(`基石节点：${top ? top.title : '—'}（PR=${top ? top.score.toFixed(4) : 0}）`);
      return {
        ok: true,
        summary: `图谱 ${graph.nodes.length} 节点 / ${graph.edges.length} 边；综述与未来工作已生成`,
        html: survey.html,
        data: { graph, survey },
      };
    }
    case 'writing.copilot': {
      await think('生成无幻觉论文框架（仅引用用户/库内文献）…');
      const papers = await listPapers();
      const idea = ctx.idea || '带遮挡感知的校园行人检测';
      const out = buildOutline(idea, papers.slice(0, 6), { maxPapers: 6 });
      const spec = diagramFromIdea(idea, {});
      const mermaid = toMermaid(spec);
      await think('同步导出架构流程图脚本');
      const summary = out.usedPapers && out.usedPapers.length
        ? `框架已生成，引用 ${out.usedPapers.length} 篇真实文献`
        : '框架已生成并标出证据缺口（未编造文献）';
      return {
        ok: true,
        summary,
        html: sourceBadge('offline') + `<p>${esc(summary)}</p><div class="pre">${esc(String(out.markdown || '').slice(0, 4200))}</div><h4>架构图脚本</h4><div class="pre">${esc(mermaid)}</div>`,
        data: { outline: out, mermaid },
      };
    }
    default:
      return { ok: false, summary: '未知工具：' + step.tool };
  }
}

/**
 * 执行规划：逐步更新 status，回调 onThink / onStep
 */
export async function runAgent(goal, opts = {}) {
  const runId = uid('agent');
  const ctx = {
    question: opts.question,
    retrieveQuery: opts.retrieveQuery,
    idea: opts.idea,
  };
  const steps = planTasks(goal, { auto: opts.autoPlan !== false });
  const thoughts = [];
  const results = [];

  const onThink = (t) => {
    thoughts.push(t);
    opts.onThink && opts.onThink(t, thoughts.slice());
  };

  opts.onPlan && opts.onPlan(steps);

  for (const step of steps) {
    step.status = 'running';
    opts.onStep && opts.onStep(step, steps.slice());
    onThink({ stepId: step.id, message: `开始：${step.title} — ${step.why}`, ts: Date.now() });
    try {
      const res = await runTool(step, ctx, onThink);
      step.status = res.ok ? 'done' : 'warn';
      step.result = res;
      results.push({ stepId: step.id, ...res });
      onThink({ stepId: step.id, message: `完成：${res.summary || step.title}`, ts: Date.now() });
    } catch (e) {
      step.status = 'error';
      step.error = String(e.message || e);
      results.push({ stepId: step.id, ok: false, summary: step.error });
      onThink({ stepId: step.id, message: `失败：${step.error}`, ts: Date.now() });
    }
    opts.onStep && opts.onStep(step, steps.slice());
  }

  return {
    runId,
    goal,
    steps,
    thoughts,
    results,
    ok: results.every((r) => r.ok !== false),
  };
}

const TOOL_LABEL = {
  'library.dedupDemo': '文献库去重',
  'rag.ask': '抗幻觉问答',
  'rag.compare': '多文对比',
  'retrieve.search': '论文检索',
  'graph.survey': '引用图谱',
  'writing.copilot': '学术写作',
};
const STATUS_LABEL = {
  pending: '待执行',
  running: '进行中',
  done: '已完成',
  warn: '需留意',
  error: '失败',
};

export function renderPlanHtml(steps) {
  return `<ol class="agent-plan">${(steps || []).map((s) =>
    `<li class="st-${esc(s.status)}" data-step="${esc(s.id)}">
      <b>${esc(s.title)}</b>
      <span class="muted"> · ${esc(TOOL_LABEL[s.tool] || s.tool)} · ${esc(STATUS_LABEL[s.status] || s.status)}</span>
      <div class="muted">${esc(s.why || '')}</div>
      ${s.result && s.result.summary ? `<div class="agent-sum">${esc(s.result.summary)}</div>` : ''}
      ${s.error ? `<div class="agent-err">${esc(s.error)}</div>` : ''}
    </li>`
  ).join('')}</ol>`;
}

export function renderThoughtsHtml(thoughts) {
  return `<div class="agent-thoughts">${(thoughts || []).map((t) =>
    `<div class="thought"><span class="muted">${new Date(t.ts).toLocaleTimeString()}</span> ${esc(t.message)}</div>`
  ).join('')}</div>`;
}
