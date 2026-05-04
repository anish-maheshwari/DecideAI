'use strict';

// -- Page routing -----------------------------------------------------------
const pages = {
  home: document.getElementById('page-home'),
  dashboard: document.getElementById('page-dashboard')
};

function showPage(name, prefillQuery) {
  Object.values(pages).forEach(p => p && p.classList.remove('active'));
  if (pages[name]) pages[name].classList.add('active');
  window.scrollTo(0, 0);
  if (name === 'dashboard' && prefillQuery) {
    const inp = document.getElementById('query-input');
    if (inp) { inp.value = prefillQuery; inp.focus(); }
  }
  if (name === 'dashboard') {
    const inp = document.getElementById('query-input');
    if (inp && !inp.value) inp.focus();
  }
}

// Wire landing ? dashboard buttons
['hero-try-btn','header-try-btn','landing-cta-btn'].forEach(id => {
  document.getElementById(id)?.addEventListener('click', () => showPage('dashboard'));
});
document.getElementById('nav-dashboard')?.addEventListener('click', (e) => { e.preventDefault(); showPage('dashboard'); });
document.getElementById('nav-home')?.addEventListener('click', (e) => { e.preventDefault(); showPage('home'); });
document.getElementById('logo-home')?.addEventListener('click', (e) => { e.preventDefault(); showPage('home'); });

// Hero chips + example cards ? dashboard with pre-filled query
document.querySelectorAll('.hero-chip, .example-card').forEach(el => {
  el.addEventListener('click', () => {
    const q = el.dataset.query || '';
    showPage('dashboard', q);
  });
});

// -- Dashboard DOM refs -----------------------------------------------------
const queryForm    = document.getElementById('query-form');
const queryInput   = document.getElementById('query-input');
const submitBtn    = document.getElementById('submit-btn');
const btnText      = document.getElementById('btn-text');
const statusDot    = document.getElementById('status-dot');
const statusLabel  = document.getElementById('status-label');

const dashEmpty    = document.getElementById('dash-empty');
const dashPipeline = document.getElementById('dash-pipeline');
const dashResults  = document.getElementById('dash-results');
const dashError    = document.getElementById('dash-error');

// Dashboard chips
document.querySelectorAll('.dash-chip').forEach(chip => {
  chip.addEventListener('click', () => {
    if (queryInput) { queryInput.value = chip.dataset.query || ''; queryInput.focus(); }
  });
});

// New query / retry
document.getElementById('new-query-btn')?.addEventListener('click', resetDash);
document.getElementById('error-retry-btn')?.addEventListener('click', resetDash);

// Form submit
queryForm?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const q = queryInput?.value?.trim();
  if (!q) return;
  await runPipeline(q);
});

// -- Pipeline runner --------------------------------------------------------
async function runPipeline(query) {
  resetPipelineSteps();
  setStatus('running', 'Analyzing…');
  if (submitBtn) { submitBtn.disabled = true; if (btnText) btnText.textContent = 'Analyzing…'; }

  hide(dashEmpty); hide(dashResults); hide(dashError);
  show(dashPipeline);

  const preview = document.getElementById('pipeline-query-preview');
  if (preview) preview.textContent = `"${query}"`;

  try {
    const res = await fetch('/decide', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query })
    });
    if (!res.ok) throw new Error(`Server error ${res.status}`);

    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const parts = buf.split('\n\n');
      buf = parts.pop();
      for (const part of parts) {
        const t = part.trim();
        if (t.startsWith('data: ')) {
          try { handleEvent(JSON.parse(t.slice(6))); } catch {}
        }
      }
    }
  } catch (err) {
    showError(err.message || 'Network error. Is the server running?');
  } finally {
    if (submitBtn) { submitBtn.disabled = false; if (btnText) btnText.textContent = 'Get Decision'; }
  }
}

// -- Event handler ----------------------------------------------------------
function handleEvent({ step, status, data }) {
  if (step === 'error') { setStatus('error', 'Failed'); showError(data.message || 'Unknown error'); return; }
  if (step === 'complete') { setStatus('done', 'Done ?'); renderResults(data); return; }
  updateStep(step, status, data);
}

// -- Step UI ----------------------------------------------------------------
const DETAILS = {
  constraint_extraction: d => { const p=[]; if(d.budget) p.push(`Budget: ${d.budget}`); if(d.category) p.push(`Category: ${d.category}`); if(d.user_type) p.push(`User: ${d.user_type}`); return p.join(' · ') || 'Extracted'; },
  query_expansion:  d => `${d.count} queries generated`,
  web_search:       d => `${d.results_count} results fetched`,
  data_structuring: d => `${d.products_found} products` + (d.sample?.length ? `: ${d.sample.slice(0,2).join(', ')}` : ''),
  validation:       d => `${d.after}/${d.before} passed constraints`,
  decision_engine:  d => `Top: ${d.top_pick} · Score ${d.score?.toFixed(0)}/100`,
  llm_explanation:  d => d.generated_by === 'llm' ? '? Qwen 1.8B generated' : '? Template used',
};

function updateStep(stepId, status, data) {
  const el = document.getElementById(`step-${stepId}`);
  if (!el) return;
  el.className = `pipe-step ${status}`;
  if (status === 'done' && DETAILS[stepId]) {
    const d = document.getElementById(`detail-${stepId}`);
    if (d) d.textContent = DETAILS[stepId](data);
  }
}

function resetPipelineSteps() {
  const defaults = {
    constraint_extraction: 'Parsing budget, category, user type…',
    query_expansion: 'Generating targeted search queries…',
    web_search: 'Fetching real-time results via SERPER…',
    data_structuring: 'Extracting products & prices…',
    validation: 'Enforcing hard constraints…',
    decision_engine: 'Scoring: budget fit + relevance + sources…',
    llm_explanation: 'Model formats the explanation…',
  };
  document.querySelectorAll('.pipe-step').forEach(el => {
    el.className = 'pipe-step';
    const id = el.dataset.step;
    const d = document.getElementById(`detail-${id}`);
    if (d && defaults[id]) d.textContent = defaults[id];
  });
}

// -- Results renderer -------------------------------------------------------
function renderResults(data) {
  hide(dashPipeline);
  show(dashResults);
  dashResults.classList.add('fade-in');

  const best = data.best_pick;
  const product = best.product;
  const scores = best.scores;
  const explanation = data.explanation;

  // Name
  setText('result-best-name', product.name);

  // Budget badge
  const budgBadge = document.getElementById('result-budget-badge');
  if (budgBadge && data.constraints?.budget) {
    budgBadge.textContent = best.within_budget ? `? Within Budget` : `? Over Budget`;
    budgBadge.style.background = best.within_budget ? 'var(--green-dim)' : 'var(--red-dim)';
    budgBadge.style.color = best.within_budget ? 'var(--green)' : 'var(--red)';
    budgBadge.style.border = `1px solid ${best.within_budget ? 'rgba(61,214,140,0.3)' : 'rgba(240,96,96,0.3)'}`;
  }

  // Confidence ring
  const score = best.total_score;
  setText('ring-value', `${score.toFixed(0)}`);
  setTimeout(() => {
    const fill = document.getElementById('ring-fill');
    if (fill) {
      const pct = score / 100;
      const circumference = 2 * Math.PI * 26;
      fill.style.strokeDashoffset = circumference * (1 - pct);
    }
  }, 200);

  // Meta row
  const metaRow = document.getElementById('result-meta-row');
  if (metaRow) {
    metaRow.innerHTML = '';
    if (product.estimated_price) metaRow.appendChild(pill('price', `?${product.estimated_price.toLocaleString('en-IN')}`));
    else if (product.price_raw) metaRow.appendChild(pill('price', product.price_raw));
    if (data.constraints?.budget) {
      const budg = data.constraints.budget;
      const budgStr = budg >= 100000 ? `?${(budg/100000).toFixed(1)}L` : budg >= 1000 ? `?${(budg/1000).toFixed(0)}K` : `?${budg}`;
      metaRow.appendChild(pill(best.within_budget ? 'budget-ok' : 'budget-over', best.within_budget ? `? Within ${budgStr}` : `? Over ${budgStr}`));
    }
    metaRow.appendChild(pill('sources', `${product.sources?.length || 0} sources`));
  }

  // Score bars
  const scoreBars = document.getElementById('result-score-bars');
  if (scoreBars) {
    scoreBars.innerHTML = '';
    const defs = [
      { key: 'budget_fit', label: 'Budget Fit', max: 40, color: 'var(--green)' },
      { key: 'relevance', label: 'Relevance', max: 30, color: 'var(--accent)' },
      { key: 'source_quality', label: 'Source Quality', max: 20, color: 'var(--amber)' },
      { key: 'consistency', label: 'Consistency', max: 10, color: '#a78bfa' },
    ];
    defs.forEach(({ key, label, max, color }) => {
      const val = scores?.[key] ?? 0;
      const pct = (val / max) * 100;
      const cell = document.createElement('div');
      cell.className = 'score-bar-cell';
      cell.innerHTML = `<div class="score-bar-label">${label}</div><div class="score-bar-value" style="color:${color}">${val.toFixed(0)}<span style="font-size:12px;color:var(--dim)">/${max}</span></div><div class="score-bar-track"><div class="score-bar-fill" style="width:0%;background:${color}"></div></div>`;
      scoreBars.appendChild(cell);
      setTimeout(() => { cell.querySelector('.score-bar-fill').style.width = `${pct}%`; }, 300);
    });
  }

  // Explanation
  setText('result-explanation', explanation?.summary || '');
  setText('result-why-best', explanation?.why_best || '');

  // Alternatives
  const alts = data.alternatives || [];
  const altGrid = document.getElementById('alt-cards-grid');
  const altWrap = document.getElementById('result-alternatives-wrap');
  if (altGrid && alts.length) {
    altGrid.innerHTML = '';
    alts.forEach(alt => {
      const c = document.createElement('div');
      c.className = 'alt-card';
      c.innerHTML = `<div class="alt-rank">#${alt.rank}</div><div class="alt-name">${alt.product.name}</div><div class="alt-score-row">Score: <span>${alt.total_score.toFixed(0)}/100</span></div>${alt.product.estimated_price ? `<div class="alt-score-row">?${alt.product.estimated_price.toLocaleString('en-IN')}</div>` : ''}<div class="${alt.within_budget ? 'alt-budget-ok' : 'alt-budget-over'}">${alt.within_budget ? '? In budget' : '? Over budget'}</div>`;
      altGrid.appendChild(c);
    });
    show(altWrap);
  }

  // Why not others
  const whyNotList = document.getElementById('why-not-list');
  const whyNotWrap = document.getElementById('result-why-not-wrap');
  const whyNots = explanation?.why_not_others || [];
  if (whyNotList && whyNots.length) {
    whyNotList.innerHTML = '';
    whyNots.forEach(r => { const li = document.createElement('li'); li.textContent = r; whyNotList.appendChild(li); });
    show(whyNotWrap);
  }

  // Sources
  const srcGrid = document.getElementById('sources-grid');
  const srcWrap = document.getElementById('result-sources-wrap');
  const srcs = data.sources || [];
  if (srcGrid && srcs.length) {
    srcGrid.innerHTML = '';
    srcs.forEach(url => {
      const a = document.createElement('a');
      a.className = 'source-link'; a.href = url; a.target = '_blank'; a.rel = 'noopener';
      try { a.textContent = new URL(url).hostname; } catch { a.textContent = url; }
      srcGrid.appendChild(a);
    });
    show(srcWrap);
  }

  // Meta footer
  const metaFoot = document.getElementById('result-meta-footer');
  if (metaFoot) {
    const pm = data.pipeline_metadata || {};
    const t = pm.timings_ms || {};
    const chips = [['Model', pm.model || 'qwen:1.8b'], ['Total', `${t.total || 0}ms`], ['Search', `${t.web_search || 0}ms`], ['LLM', `${t.llm_explanation || 0}ms`], ['Queries', pm.queries_used || 0], ['Results', pm.search_results_processed || 0]];
    metaFoot.innerHTML = chips.map(([k, v]) => `<span class="meta-chip">${k}: <b>${v}</b></span>`).join('');
  }

  // Add SVG gradient defs
  const svg = document.querySelector('.confidence-ring');
  if (svg && !svg.querySelector('defs')) {
    svg.insertAdjacentHTML('afterbegin', `<defs><linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="0%"><stop offset="0%" style="stop-color:var(--accent)"/><stop offset="100%" style="stop-color:var(--green)"/></linearGradient></defs>`);
  }

  setTimeout(() => dashResults.scrollIntoView({ behavior: 'smooth', block: 'start' }), 100);
}

// -- Utilities --------------------------------------------------------------
function show(el) { if (el) { el.style.display = ''; } }
function hide(el) { if (el) el.style.display = 'none'; }
function setText(id, text) { const el = document.getElementById(id); if (el) el.textContent = text; }
function pill(cls, text) { const s = document.createElement('span'); s.className = `meta-pill ${cls}`; s.textContent = text; return s; }
function setStatus(state, label) {
  if (statusDot) { statusDot.className = `dash-status-dot ${state}`; }
  if (statusLabel) statusLabel.textContent = label;
}
function showError(msg) {
  setStatus('error', 'Error');
  hide(dashPipeline); hide(dashResults);
  setText('error-body', msg);
  show(dashError);
}
function resetDash() {
  hide(dashPipeline); hide(dashResults); hide(dashError);
  resetPipelineSteps();
  setStatus('', 'Ready');
  show(dashEmpty);
  if (queryInput) { queryInput.value = ''; queryInput.focus(); }
}
