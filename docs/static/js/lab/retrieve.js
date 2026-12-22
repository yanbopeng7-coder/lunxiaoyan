/**
 * M4：论文检索 / arXiv 追踪 / 智能推荐
 */
import { contentTokens, jaccard, esc, trimQuote, uid } from './core.js';
import { parseStructuredText } from './library.js';

function apiBase() {
  if (typeof window === 'undefined') return '';
  const raw = window.PUBLIC_API_BASE || window.LX_API_BASE || '';
  return String(raw).replace(/\/$/, '');
}

function isStaticHost() {
  if (typeof location === 'undefined') return false;
  const h = location.hostname || '';
  return location.protocol === 'file:' || /github\.io$/i.test(h);
}

function fetchWithTimeout(url, ms) {
  const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timer = setTimeout(() => { if (ctrl) ctrl.abort(); }, ms || 8000);
  const headers = {};
  const base = apiBase();
  if (base && String(url).indexOf(base) === 0) headers['X-Pinggy-No-Screen'] = '1';
  return fetch(url, { cache: 'no-store', headers: headers, signal: ctrl ? ctrl.signal : undefined }).finally(() => clearTimeout(timer));
}

function proxySearchUrl(q, max, year, cat) {
  const base = apiBase();
  // GitHub Pages 没有 /api/arxiv；没有公网后端时不要先打一个必然 404 的地址
  if (isStaticHost() && !base) return '';
  return `${base}/api/arxiv?q=${encodeURIComponent(q)}&max=${max}&year=${encodeURIComponent(year || '')}&cat=${encodeURIComponent(cat || '')}`;
}

function invertAbstract(inv) {
  if (!inv || typeof inv !== 'object') return '';
  const words = [];
  Object.keys(inv).forEach((w) => {
    (inv[w] || []).forEach((i) => { words[i] = w; });
  });
  return words.filter(Boolean).join(' ');
}

function arxivIdFromWork(work) {
  const ids = (work && work.ids) || {};
  const raw = String(ids.arxiv || ids.doi || '');
  const fromIds = raw.match(/(\d{4}\.\d{4,5})(?:v\d+)?/i);
  if (fromIds) return fromIds[1];
  const locs = []
    .concat(work.locations || [])
    .concat(work.best_oa_location ? [work.best_oa_location] : [])
    .concat(work.primary_location ? [work.primary_location] : []);
  for (let i = 0; i < locs.length; i++) {
    const u = String((locs[i] && (locs[i].landing_page_url || locs[i].pdf_url)) || '');
    const m = u.match(/arxiv\.org\/(?:abs|pdf|html)\/(\d{4}\.\d{4,5})/i);
    if (m) return m[1];
  }
  return '';
}

function githubFromText(text) {
  const m = String(text || '').match(/https?:\/\/github\.com\/[^\s)>\]]+/i);
  return m ? m[0].replace(/[.,;]+$/, '') : '';
}

function workToItem(work) {
  const arxivId = arxivIdFromWork(work);
  const summary = invertAbstract(work.abstract_inverted_index).replace(/\s+/g, ' ').trim();
  const authors = (work.authorships || [])
    .map((a) => (a && a.author && a.author.display_name) || '')
    .filter(Boolean)
    .slice(0, 6)
    .join(', ');
  const year = work.publication_year ? String(work.publication_year) : '';
  const published = (work.publication_date || year || '').slice(0, 10);
  const oa = (work.open_access && work.open_access.oa_url) || '';
  const pdf = arxivId ? ('https://arxiv.org/pdf/' + arxivId) : oa;
  const abs = arxivId ? ('https://arxiv.org/abs/' + arxivId) : (work.doi || oa || '');
  return {
    id: arxivId || String(work.id || '').split('/').pop(),
    title: work.display_name || work.title || '',
    authors,
    summary: summary.slice(0, 1200),
    published,
    cat: '',
    pdf,
    abs,
    github: githubFromText(summary),
  };
}

async function searchOpenAlex(q, { max = 8, year = '' } = {}) {
  const n = Math.min(Math.max(Number(max) || 8, 1), 20);
  let url = 'https://api.openalex.org/works?search=' + encodeURIComponent(q) + '&per-page=' + n;
  if (/^\d{4}$/.test(String(year || ''))) url += '&filter=publication_year:' + year;
  if (/^\d{4}\.\d{4,5}(v\d+)?$/.test(q)) {
    url = 'https://api.openalex.org/works?filter=ids.arxiv:' + encodeURIComponent(q.replace(/v\d+$/, '')) + '&per-page=1';
  }
  const r = await fetchWithTimeout(url, 8000);
  if (!r.ok) throw new Error('HTTP ' + r.status);
  const data = await r.json();
  const items = (data.results || []).map(workToItem).filter((it) => it.title);
  if (!items.length) throw new Error('empty');
  return items;
}

function stripTags(s) {
  return String(s || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
}

function crossrefToItem(work) {
  const doi = String(work.DOI || '');
  const arxiv = (doi.match(/arxiv\.(\d{4}\.\d{4,5})/i) || [])[1] || '';
  const authors = (work.author || [])
    .map((a) => [a.given, a.family].filter(Boolean).join(' '))
    .filter(Boolean)
    .slice(0, 6)
    .join(', ');
  const parts = (((work.issued || {})['date-parts'] || [])[0] || []);
  const published = parts.length ? parts.join('-') : '';
  const pdfLink = ((work.link || []).find((l) => /pdf/i.test(l['content-type'] || '') || /pdf/i.test(l.URL || '')) || {}).URL || '';
  const summary = stripTags(work.abstract || work.subtitle || '');
  return {
    id: arxiv || doi,
    title: ((work.title || [])[0] || '').trim(),
    authors,
    summary: summary.slice(0, 1200),
    published,
    cat: '',
    pdf: arxiv ? ('https://arxiv.org/pdf/' + arxiv) : pdfLink,
    abs: arxiv ? ('https://arxiv.org/abs/' + arxiv) : (work.URL || (doi ? ('https://doi.org/' + doi) : '')),
    github: githubFromText(summary),
  };
}

function arxivIdQuery(q) {
  const m = String(q || '').trim().match(/^(\d{4}\.\d{4,5})(?:v\d+)?$/);
  return m ? m[1] : '';
}

function arxivCard(id, extra) {
  const known = offlineDemo('attention bert gpt transformer', '', '').find((it) => it.id === id) || {};
  return {
    id,
    title: (extra && extra.title) || known.title || ('arXiv ' + id),
    authors: (extra && extra.authors) || known.authors || '',
    summary: (extra && extra.summary) || known.summary || '打开 arXiv 页面查看摘要、PDF 和版本记录。',
    published: (extra && extra.published) || known.published || '',
    cat: known.cat || '',
    pdf: 'https://arxiv.org/pdf/' + id,
    abs: 'https://arxiv.org/abs/' + id,
    github: (extra && extra.github) || known.github || '',
  };
}

async function searchCrossref(q, { max = 8, year = '' } = {}) {
  const n = Math.min(Math.max(Number(max) || 8, 1), 20);
  const aid = arxivIdQuery(q);
  // 编号检索不能拿 Crossref 做模糊匹配，否则会命中无关 DOI
  if (aid) throw new Error('skip-id');
  let url = 'https://api.crossref.org/works?query.title=' + encodeURIComponent(q) + '&rows=' + n;
  if (/^\d{4}$/.test(String(year || ''))) url += '&filter=from-pub-date:' + year + ',until-pub-date:' + year;
  const r = await fetchWithTimeout(url, 8000);
  if (!r.ok) throw new Error('HTTP ' + r.status);
  const data = await r.json();
  const toks = contentTokens(q);
  const items = (((data.message || {}).items) || []).map(crossrefToItem).filter((it) => {
    if (!it.title) return false;
    if (!toks.length) return true;
    const bag = String(it.title + ' ' + (it.summary || '')).toLowerCase();
    return toks.some((t) => bag.indexOf(String(t).toLowerCase()) >= 0);
  });
  if (!items.length) throw new Error('empty');
  return items;
}

export async function searchArxiv(query, { max = 8, year = '', cat = '' } = {}) {
  const q = String(query || '').trim();
  if (!q) return { ok: false, error: '请输入检索词', items: [] };
  const proxy = proxySearchUrl(q, max, year, cat);
  if (proxy) {
    try {
      const r = await fetchWithTimeout(proxy, 8000);
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const data = await r.json();
      const items = data.items || [];
      if (items.length) return { ok: true, items, source: data.source || 'arxiv' };
    } catch (e) { /* 继续走公开学术检索 */ }
  }
  try {
    const items = await searchOpenAlex(q, { max, year });
    const filtered = cat ? items.filter((it) => !it.cat || it.cat === cat) : items;
    return { ok: true, items: filtered.length ? filtered : items, source: 'openalex' };
  } catch (e) { /* 再试 Crossref */ }
  try {
    const items = await searchCrossref(q, { max, year });
    return { ok: true, items, source: 'crossref' };
  } catch (e) { /* 编号检索或公开接口都失败时，仍给出可打开的链接 */ }
  const aid = arxivIdQuery(q);
  if (aid) return { ok: true, items: [arxivCard(aid)], source: 'arxiv-link' };
  return { ok: true, offline: true, items: offlineDemo(q, year, cat), source: 'offline-demo' };
}

function offlineDemo(q, year, cat) {
  const all = [
    {
      id: '1706.03762',
      title: 'Attention Is All You Need',
      authors: 'Vaswani et al.',
      summary: 'Transformer architecture based solely on attention mechanisms.',
      published: '2017-06-12',
      cat: 'cs.CL',
      pdf: 'https://arxiv.org/pdf/1706.03762',
      github: 'https://github.com/tensorflow/tensor2tensor',
      scoreHint: 0.95,
    },
    {
      id: '1810.04805',
      title: 'BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding',
      authors: 'Devlin et al.',
      summary: 'Bidirectional Encoder Representations from Transformers.',
      published: '2018-10-11',
      cat: 'cs.CL',
      pdf: 'https://arxiv.org/pdf/1810.04805',
      github: 'https://github.com/google-research/bert',
      scoreHint: 0.9,
    },
    {
      id: '2005.14165',
      title: 'Language Models are Few-Shot Learners (GPT-3)',
      authors: 'Brown et al.',
      summary: '175B parameter autoregressive language model, evaluated in few-shot settings without task-specific fine-tuning.',
      published: '2020-05-28',
      cat: 'cs.CL',
      pdf: 'https://arxiv.org/pdf/2005.14165',
      github: '',
      scoreHint: 0.88,
    },
    {
      id: '1409.0473',
      title: 'Neural Machine Translation by Jointly Learning to Align and Translate',
      authors: 'Bahdanau et al.',
      summary: 'Introduces the attention mechanism for neural machine translation, letting the decoder align to relevant source positions.',
      published: '2014-09-01',
      cat: 'cs.CL',
      pdf: 'https://arxiv.org/pdf/1409.0473',
      github: '',
      scoreHint: 0.8,
    },
    {
      id: '1512.03385',
      title: 'Deep Residual Learning for Image Recognition',
      authors: 'He et al.',
      summary: 'Residual connections let very deep convolutional networks train for image recognition. Often cited beside Transformer layer norms.',
      published: '2015-12-10',
      cat: 'cs.CV',
      pdf: 'https://arxiv.org/pdf/1512.03385',
      github: 'https://github.com/KaimingHe/deep-residual-networks',
      scoreHint: 0.7,
    },
    {
      id: '1910.10683',
      title: 'Exploring the Limits of Transfer Learning with a Unified Text-to-Text Transformer',
      authors: 'Raffel et al.',
      summary: 'T5 casts every NLP task as text-to-text and studies how scale, objectives, and data affect transfer from a Transformer.',
      published: '2019-10-23',
      cat: 'cs.LG',
      pdf: 'https://arxiv.org/pdf/1910.10683',
      github: 'https://github.com/google-research/text-to-text-transfer-transformer',
      scoreHint: 0.86,
    },
  ];
  const toks = new Set(contentTokens(q));
  return all
    .map((it) => {
      const bag = new Set(contentTokens(it.title + ' ' + it.summary));
      let inter = 0;
      for (const t of toks) if (bag.has(t)) inter++;
      return { ...it, scoreHint: inter / Math.max(1, toks.size) };
    })
    .filter((it) => it.scoreHint > 0 || /attention|bert|gpt|transformer/i.test(q))
    .filter((it) => !year || String(it.published || '').startsWith(String(year)))
    .filter((it) => !cat || it.cat === cat)
    .sort((a, b) => b.scoreHint - a.scoreHint);
}

export function filterQuality(items) {
  return (items || []).filter((it) => {
    const s = String(it.summary || '');
    if (s.length < 40 && !(it.title && it.id)) return false;
    if (/workshop poster abstract only/i.test(s)) return false;
    return true;
  }).map((it) => ({
    ...it,
    gold: !!it.github,
    reason: it.github
      ? '附带 GitHub 开源，易复现，优先推荐'
      : '相关性匹配；暂未检测到官方代码链接',
  }));
}

export function refLineToQuery(line) {
  return String(line || '')
    .replace(/^\[\d+\]\s*/, '')
    .replace(/https?:\/\/\S+/g, '')
    .slice(0, 120)
    .trim();
}

export async function drillDownRefs(refText) {
  const lines = String(refText || '').split(/\n+/).map((s) => s.trim()).filter(Boolean);
  const out = [];
  for (const line of lines.slice(0, 5)) {
    const q = refLineToQuery(line);
    const res = await searchArxiv(q, { max: 3 });
    const best = filterQuality(res.items)[0];
    out.push({ query: q, hit: best || null, offline: !!res.offline });
  }
  return out;
}

export async function recommendFromLibrary(papers, { likes = {}, dislikes = {} } = {}) {
  if (!papers.length) return [];
  const corpus = papers.map((p) => ({
    p,
    bag: new Set(contentTokens((p.title || '') + ' ' + (p.abstract || '') + ' ' + (p.text || '').slice(0, 2000))),
  }));
  const recs = [];
  for (let i = 0; i < corpus.length; i++) {
    for (let j = i + 1; j < corpus.length; j++) {
      const sim = jaccard(corpus[i].bag, corpus[j].bag);
      if (sim < 0.05) continue;
      recs.push({
        a: corpus[i].p,
        b: corpus[j].p,
        score: sim,
        reason: `与库内文献词袋相关度 ${(sim * 100).toFixed(1)}%`,
      });
    }
  }
  // 外部推荐优先走实时检索，失败才用本地样例
  let seeds = [];
  try {
    const live = await searchArxiv(papers[0].title || papers[0].abstract || 'transformer', { max: 6 });
    seeds = live.items || [];
  } catch (e) {
    seeds = [];
  }
  if (!seeds.length) seeds = offlineDemo(papers[0].title || 'transformer');
  seeds.forEach((s) => {
    const already = papers.some((p) => (p.arxiv || '').includes(s.id) || normalizeLoose(p.title) === normalizeLoose(s.title));
    if (already) return;
    let score = s.scoreHint || 0.5;
    if (s.github) score += 0.15;
    if (likes[s.id]) score += 0.2;
    if (dislikes[s.id]) score -= 0.4;
    recs.push({
      external: s,
      score,
      reason: s.github ? '领域相关且含 GitHub 代码' : '与本地库主题相近',
    });
  });
  recs.sort((a, b) => b.score - a.score);
  return recs.slice(0, 12);
}

function normalizeLoose(s) {
  return String(s || '').toLowerCase().replace(/[^a-z0-9\u4e00-\u9fff]+/g, '');
}

export function itemToPaperDraft(item) {
  const raw = `Title: ${item.title}
Authors: ${item.authors || ''}
arXiv: ${item.id}
Abstract: ${item.summary || ''}

1 Introduction
Auto-imported metadata from arXiv search. Full PDF can be uploaded later for fine-grained parse.

References
[1] ${item.title}. arXiv:${item.id}.
`;
  return parseStructuredText(raw, {
    id: uid('arx'),
    filename: (item.id || 'arxiv') + '.txt',
    source: 'arxiv',
    arxiv: item.id,
  });
}

export function renderSearchResults(items) {
  if (!items.length) return '<p class="muted">无结果</p>';
  return items.map((it) => {
    const arxivId = /^\d{4}\.\d{4,5}/.test(String(it.id || '')) ? String(it.id).replace(/v\d+$/, '') : '';
    const arxivHref = (it.abs && /arxiv\.org/i.test(it.abs)) ? it.abs : (arxivId ? ('https://arxiv.org/abs/' + arxivId) : '');
    const origHref = (!arxivHref && it.abs) ? it.abs : '';
    return `
    <div class="hit-card" data-arxiv="${esc(it.id)}">
      <b>${esc(it.title)}</b>
      <div class="muted">${esc(it.authors || '')} · ${esc(it.published || '')} ${it.github ? '· <span class="tag-gold">GitHub</span>' : ''}</div>
      <p>${esc(trimQuote(it.summary || it.title, 180))}</p>
      <p class="muted">${esc(it.reason || '')}</p>
      <button type="button" class="btn ghost btn-ingest" data-id="${esc(it.id)}">入库</button>
      ${arxivHref ? `<a class="btn ghost" href="${esc(arxivHref)}" target="_blank" rel="noopener">arXiv</a>` : ''}
      ${origHref ? `<a class="btn ghost" href="${esc(origHref)}" target="_blank" rel="noopener">原文</a>` : ''}
      ${it.pdf ? `<a class="btn ghost" href="${esc(it.pdf)}" target="_blank" rel="noopener">PDF</a>` : ''}
      ${it.github ? `<a class="btn ghost" href="${esc(it.github)}" target="_blank" rel="noopener">GitHub</a>` : ''}
      <button type="button" class="btn ghost btn-like" data-id="${esc(it.id)}">赞</button>
      <button type="button" class="btn ghost btn-dislike" data-id="${esc(it.id)}">踩</button>
    </div>`;
  }).join('');
}
