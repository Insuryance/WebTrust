{
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pts = p => p === 'gate' ? 'gate' : (p > 0 ? '+' + p : String(p).replace('-', '−'));
const STATE = {
  agreed: 'Maker and checker agree',
  riskier_published: 'One band apart: the riskier band is shown',
  under_review: 'Two or more bands apart: held for a person to review',
  maker_only: 'Checker not run'
};
let QUESTIONS = [];

/* ---------- routing ---------- */
function route() {
  const v = (location.hash || '#check').slice(1);
  const view = ['check', 'checks', 'accuracy'].includes(v) ? v : 'check';
  document.querySelectorAll('.view').forEach(s => s.hidden = s.id !== 'view-' + view);
  document.querySelectorAll('[data-nav]').forEach(a => a.dataset.nav === view ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  if (view === 'checks') loadCatalog();
  if (view === 'accuracy') loadBench();
}
window.addEventListener('hashchange', route);

/* ---------- questions ---------- */
async function loadQuestions() {
  QUESTIONS = await (await fetch('/api/questions')).json();
  $('#questions').innerHTML = QUESTIONS.map(q => `
    <fieldset class="q" id="q-${q.id}"><legend>${esc(q.question)}</legend>
      ${q.hint ? `<p class="qh">${esc(q.hint)}</p>` : ''}
      ${q.answers.map((a, i) => `<label class="opt"><input type="${q.multi ? 'checkbox' : 'radio'}" name="${q.id}" value="${i}"> <span>${esc(a.text)}</span></label>`).join('')}
    </fieldset>`).join('');
  $('#questions').addEventListener('change', countAnswers);
}
function answers() {
  const out = {};
  for (const q of QUESTIONS) {
    const picked = [...document.querySelectorAll(`input[name="${q.id}"]:checked`)].map(i => +i.value);
    if (picked.length) out[q.id] = q.multi ? picked : picked[0];
  }
  return out;
}
function countAnswers() {
  const n = Object.keys(answers()).length;
  $('#ctxcount').textContent = n ? `(${n} of ${QUESTIONS.length} answered)` : '';
}

/* ---------- examples ---------- */
async function loadExamples() {
  const ex = await (await fetch('/api/examples')).json();
  $('#examples').innerHTML = ex.map(e => `<button type="button" class="ghost" data-ex="${esc(e.name)}">${esc(e.label)}</button>`).join('');
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-ex]');
  if (b) run(`/api/example/${encodeURIComponent(b.dataset.ex)}`, Object.keys(answers()).length ? answers() : null, b.textContent);
});

/* ---------- scanning ---------- */
$('#scanform').addEventListener('submit', e => {
  e.preventDefault();
  const url = $('#url').value.trim();
  if (!url) return;
  run('/api/scan', {url, answers: answers(), checker: true}, url);
});

async function run(endpoint, body, label) {
  const go = $('#go');
  go.disabled = true;
  $('#result').innerHTML = '';
  $('#status').textContent = `Maker scan of ${label}: capturing the page, domain and certificate…`;
  const t = setTimeout(() => $('#status').textContent = 'Checker scan: a second, independent capture from a phone…', 4500);
  try {
    const r = await fetch(endpoint, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: body ? JSON.stringify(body) : null});
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'The check could not run.');
    $('#status').textContent = '';
    render(d);
  } catch (err) {
    $('#status').textContent = err.message;
  } finally {
    clearTimeout(t);
    go.disabled = false;
  }
}

function tone(d) {
  if (d.state === 'under_review' || d.verdict === 'Not enough evidence') return 'mid';
  return d.band === 'Low risk' ? 'low' : d.band === 'Unverified' ? 'mid' : '';
}

function row(points, title, sub, ev) {
  const cls = points === 'gate' ? 'gate' : points > 0 ? 'red' : points < 0 ? 'grn' : '';
  return `<div class="row"><div class="pts ${cls}">${pts(points)}</div><div class="what"><b>${esc(title)}</b>${sub ? `<span>${esc(sub)}</span>` : ''}</div><div class="ev">${esc(ev)}</div></div>`;
}

function render(d) {
  const m = d.evidence?.maker || {}, c = d.evidence?.checker || {};
  const gates = d.gates || [];
  const custGates = gates.filter(g => g.source);
  const siteGates = gates.filter(g => !g.source);
  const reproduced = siteGates.length;
  const unconfirmed = d.unconfirmed_gates || [];
  const stampSub = d.state === 'agreed' ? 'maker and checker agree' : d.state === 'under_review' ? 'under review' : d.state === 'riskier_published' ? 'riskier band shown' : 'single pass';

  $('#result').innerHTML = `
  <div class="forms">
    <div class="sheet maker">
      <h2>Maker scan</h2>
      <div class="typed" style="margin-bottom:6px">${esc(d.url)}</div>
      <div class="big"><b>${d.risk_score}%</b><span>chance this website is a fraud</span></div>
      <div class="field"><span>Verdict</span><span>${esc(d.verdict)}</span></div>
      <div class="field"><span>Captured as</span><span>Desktop browser, ${esc(m.final_url ? new URL(m.final_url).hostname : d.site)}</span></div>
      <div class="field"><span>Checks run</span><span>${d.checks_run} of ${d.checks_in_catalog}; ${Math.round(d.confidence * 100)}% could be evaluated</span></div>
      <div class="field"><span>Industry rules</span><span>${d.verticals.length ? esc(d.verticals.join(', ')) : 'none matched'}</span></div>
      <div class="pad"></div><div class="copy">White copy: maker. Weighted rules, worst result per group.</div>
    </div>
    <div class="sheet checker">
      <h2>Checker scan</h2>
      ${d.checker ? `
      <div class="field"><span>Captured as</span><span>iPhone, arriving from Facebook, separately</span></div>
      <div class="field"><span>Its own verdict</span><span class="typed">${esc(d.checker.band)}</span></div>
      <div class="field"><span>Proof reproduced</span><span>${reproduced} kept${unconfirmed.length ? `, ${unconfirmed.length} downgraded (${esc(unconfirmed.join(', '))})` : ''}</span></div>
      <div class="field"><span>Same page for both</span><span>${d.cloaking ? esc(d.cloaking) : 'Yes'}</span></div>
      <div class="field"><span>Outcome</span><span>${esc(STATE[d.state])}</span></div>` : `<p>Checker not run.</p>`}
      <div class="pad"></div><div class="copy">Canary copy: checker. Counts red groups on its own capture, blind to the maker.</div>
    </div>
    <div class="stamp land ${tone(d)}" aria-hidden="true">${esc(d.verdict)}<small>${esc(stampSub)}</small></div>
  </div>

  <div class="ledger">
    ${siteGates.length || custGates.length ? `<h3>Proof of fabrication <small>any one of these decides it</small></h3>
      ${siteGates.map(g => row('gate', g.check, g.id, g.evidence)).join('')}
      ${custGates.map(g => row('gate', g.text, 'From what happened to you', '')).join('')}` : ''}
    ${d.red_flags.length ? `<h3>Red flags <small>the worst result in each group counts</small></h3>
      ${d.red_flags.map(r => row(r.points, r.check, `${r.id}, ${r.group}`, r.evidence)).join('')}` : ''}
    ${(d.customer.length || d.combinations.length) ? `<h3>From what happened to you</h3>
      ${d.customer.filter(e => !e.gate).map(e => row(e.points, e.text, e.note || e.question, '')).join('')}
      ${d.combinations.map(e => row(e.points, e.text, 'Combination', '')).join('')}` : ''}
    ${d.green_flags.length ? `<h3>In its favour <small>capped at −8 in total</small></h3>
      ${d.green_flags.map(r => row(r.points, r.check, r.id, r.evidence)).join('')}` : ''}
    ${!gates.length && !d.red_flags.length && !d.green_flags.length ? `<h3>Nothing decisive found</h3>` : ''}
    <div class="trace">
      <div><b>Score</b>${d.score}</div>
      <div><b>Rules version</b><span class="typed">${esc(d.rules_version)}</span></div>
      <div><b>Evidence items</b>${Object.keys(m.evidence || {}).length} maker, ${Object.keys(c.evidence || {}).length} checker</div>
    </div>
    ${d.also_seen.length ? `<details class="more"><summary>Also seen, not counted (${d.also_seen.length})</summary>
      <p>Weaker results in a group that already has a worse one.</p>
      ${d.also_seen.map(r => row(r.points, r.check, r.id, r.evidence)).join('')}</details>` : ''}
    ${d.unknown.length ? `<details class="more"><summary>Couldn't check (${d.unknown.length})</summary>
      <p>${esc(d.unknown.join(', '))}</p></details>` : ''}
    <h3>Before you pay</h3>
    <ol class="next">${nextSteps(d).map(s => `<li>${esc(s)}</li>`).join('')}</ol>
  </div>`;
  $('#result').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start'});
}

function nextSteps(d) {
  const out = [];
  if (d.gates.length) out.push("Don't pay or share any codes. If money already left, call your bank or card issuer now, then report it at ReportFraud.ftc.gov and ic3.gov.");
  out.push('Pay only by credit card, which you can dispute. Never by Zelle, wire, gift card or crypto to someone you have not verified.');
  out.push('Look up the business on the Secretary of State site for its state. The name, status and address must match.');
  out.push('Contact the company on a number you look up yourself, never one from the message or the site.');
  return out.slice(0, d.gates.length ? 3 : 4);
}

/* ---------- catalog ---------- */
let CAT = null;
async function loadCatalog() {
  if (!CAT) CAT = await (await fetch('/api/catalog')).json();
  const auto = CAT.filter(c => c.implemented).length;
  $('#catlede').textContent = `${CAT.length} checks across every website and nine US industries. ${auto} run automatically; the rest need a person or a public registry.`;
  drawCatalog();
}
function drawCatalog() {
  const q = $('#catq').value.trim().toLowerCase(), onlyAuto = $('#catauto').checked;
  const rows = CAT.filter(c => (!onlyAuto || c.implemented) && (!q || JSON.stringify(c).toLowerCase().includes(q)));
  const groups = [...new Set(rows.map(r => r.group))];
  $('#catalog').innerHTML = groups.map(g => {
    const rs = rows.filter(r => r.group === g);
    return `<section class="group"><h2>${esc(g)}<small>${rs.filter(r => r.implemented).length} of ${rs.length} automated</small></h2>
      ${rs.map(r => `<div class="crow"><div class="id"><i class="${r.implemented ? '' : 'no'}" title="${r.implemented ? 'Automated' : 'Manual or planned'}">${r.implemented ? '●' : '○'}</i> ${esc(r.id)}</div>
        <div><b>${esc(r.check)}</b></div><div class="how">${esc(r.how)}</div><div class="p">${esc(r.points)}${calNote(r)}</div></div>`).join('')}</section>`;
  }).join('') || '<p>No checks match. Clear the search to see them all.</p>';
}
function calNote(r) {
  const m = Object.entries(r.calibrated || {});
  if (!m.length) return '';
  const sign = v => (v > 0 ? '+' : '') + v;
  return `<span class="cal">counted as ${m.map(([from, to]) => `${esc(sign(+from))} → ${esc(sign(to))}`).join(', ')} after calibration</span>`;
}
$('#catq').addEventListener('input', () => CAT && drawCatalog());
$('#catauto').addEventListener('change', () => CAT && drawCatalog());

/* ---------- accuracy ---------- */
async function loadBench() {
  const b = await (await fetch('/api/benchmark')).json();
  if (b.available === false) {
    $('#bench').innerHTML = `<p class="lede">No benchmark results here yet. Run <span class="typed">python benchmarks/build_dataset.py</span> then <span class="typed">webtrust bench benchmarks/dataset.csv</span>, or see the README for the latest published run.</p>`;
    return;
  }
  const m = b.metrics, mc = b.maker_checker, pct = x => (x * 100).toFixed(1) + '%';
  $('#bench').innerHTML = `
    <p class="lede">${b.n_scanned} live websites scanned on ${esc(b.date)}: ${b.n_fake} known fakes and ${b.n_real} genuine sites. A site counts as flagged at High risk or above.${b.split === 'holdout' ? ' None of these sites were used to tune the rules: they come from the holdout half of every source.' : ''}</p>
    <div class="figs">
      <div><b>${pct(m.accuracy)}</b><span>accuracy</span></div>
      <div><b>${pct(m.precision)}</b><span>of flagged sites were fake</span></div>
      <div><b>${pct(m.recall)}</b><span>of fakes were caught</span></div>
      <div><b>${pct(m.fpr)}</b><span>of genuine sites wrongly flagged</span></div>
    </div>
    <div class="panel"><h2>Where it was right and wrong</h2>
      <div class="cm"><div class="h"></div><div class="h">Flagged</div><div class="h">Not flagged</div>
        <div class="h">Fake</div><div class="ok"><span class="n">${m.tp}</span></div><div class="bad"><span class="n">${m.fn}</span></div>
        <div class="h">Genuine</div><div class="bad"><span class="n">${m.fp}</span></div><div class="ok"><span class="n">${m.tn}</span></div></div></div>
    ${b.baseline ? `<div class="panel"><h2>Against the first live run</h2><div class="scroll"><table class="tbl"><thead><tr><th>Run</th><th class="n">Sites</th><th class="n">Accuracy</th><th class="n">Fakes caught</th><th class="n">Genuine wrongly flagged</th></tr></thead><tbody>
      <tr><td>${esc(b.baseline.date)}, first rules</td><td class="n">${b.baseline.n_scanned}</td><td class="n">${pct(b.baseline.metrics.accuracy)}</td><td class="n">${pct(b.baseline.metrics.recall)}</td><td class="n">${pct(b.baseline.metrics.fpr)}</td></tr>
      <tr><td>${esc(b.date)}, current rules</td><td class="n">${b.n_scanned}</td><td class="n">${pct(m.accuracy)}</td><td class="n">${pct(m.recall)}</td><td class="n">${pct(m.fpr)}</td></tr></tbody></table></div></div>` : ''}
    <div class="panel"><h2>Maker-checker</h2>
      <p>${pct(mc.agreed)} of verdicts agreed automatically, ${pct(mc.riskier)} were one band apart and ${pct(mc.under_review)} went to review. On the sites decided automatically, accuracy was ${pct(mc.auto_accuracy)}.</p></div>
    <div class="panel"><h2>By source</h2><div class="scroll"><table class="tbl"><thead><tr><th>Source</th><th class="n">Sites</th><th class="n">Flagged</th></tr></thead><tbody>
      ${b.by_source.map(s => `<tr><td>${esc(s.source)}</td><td class="n">${s.n}</td><td class="n">${pct(s.flag_rate)}</td></tr>`).join('')}</tbody></table></div></div>
    <div class="panel"><h2>Checks that separated fakes from genuine sites</h2><div class="scroll"><table class="tbl"><thead><tr><th>Check</th><th class="n">On fakes</th><th class="n">On genuine</th></tr></thead><tbody>
      ${b.top_checks.slice(0, 15).map(t => `<tr><td>${esc(t.id)} ${esc(t.check)}</td><td class="n">${pct(t.fake_rate)}</td><td class="n">${pct(t.real_rate)}</td></tr>`).join('')}</tbody></table></div></div>`;
}

route();
loadQuestions();
loadExamples();
}
