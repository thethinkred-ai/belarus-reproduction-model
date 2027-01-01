'use strict';
const $ = (id) => document.getElementById(id);
const fmt = (v, d = 1) => (v === null || v === undefined || isNaN(v)) ? '—' : Number(v).toLocaleString('ru-RU', { maximumFractionDigits: d, minimumFractionDigits: d });
const B = 1e9, M = 1e6, T = 1e3;

let META = null, HIST = [], SCEN = [], RUNS = {};
let curKey = 'S0', curRows = [], cmpKeys = new Set(['S0']);

function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }

/* ---------------- SVG-график ---------------- */
function lineChart(el, series, opts) {
  opts = opts || {};
  const W = 520, H = 250, L = 58, R = 12, Tp = 12, Bt = 28;
  const iw = W - L - R, ih = H - Tp - Bt;
  let xs = [], ys = [];
  series.forEach(s => s.points.forEach(p => { xs.push(p[0]); ys.push(p[1]); }));
  if (!xs.length) { el.innerHTML = '<p class="small">нет данных</p>'; return; }
  let x0 = opts.x0 ?? Math.min(...xs), x1 = opts.x1 ?? Math.max(...xs);
  let y0 = opts.y0 ?? Math.min(...ys, 0), y1 = opts.y1 ?? Math.max(...ys);
  if (y1 === y0) y1 = y0 + 1;
  const pad = (y1 - y0) * 0.06; y1 += pad; if (y0 < 0) y0 -= pad;
  const X = v => L + (v - x0) / (x1 - x0) * iw;
  const Y = v => Tp + ih - (v - y0) / (y1 - y0) * ih;
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img">`;
  for (let i = 0; i <= 4; i++) {
    const yv = y0 + (y1 - y0) * i / 4, y = Y(yv);
    s += `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" stroke="#e4e4e0" stroke-width="1"/>`;
    s += `<text x="${L - 6}" y="${y + 4}" font-size="11" fill="#5c6470" text-anchor="end">${fmt(yv, Math.abs(y1 - y0) < 5 ? 2 : 0)}</text>`;
  }
  const step = Math.ceil((x1 - x0) / 6);
  for (let xv = x0; xv <= x1; xv += step) {
    s += `<text x="${X(xv)}" y="${H - 8}" font-size="11" fill="#5c6470" text-anchor="middle">${xv}</text>`;
  }
  series.forEach(se => {
    if (!se.points.length) return;
    const d = se.points.map((p, i) => (i ? 'L' : 'M') + X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join(' ');
    s += `<path d="${d}" fill="none" stroke="${se.color}" stroke-width="${se.w || 2}" ${se.dash ? 'stroke-dasharray="5 4"' : ''} stroke-linejoin="round"/>`;
  });
  s += '</svg>';
  el.innerHTML = s;
}

function stackedArea(el, rows, keys, names, colors) {
  const W = 520, H = 250, L = 46, R = 10, Tp = 10, Bt = 28;
  const iw = W - L - R, ih = H - Tp - Bt;
  const x0 = rows[0].year, x1 = rows[rows.length - 1].year;
  const X = v => L + (v - x0) / (x1 - x0) * iw;
  const Y = v => Tp + ih - v * ih;
  let cum = rows.map(() => 0);
  const paths = [];
  keys.forEach((k, idx) => {
    const up = rows.map((r, i) => { cum[i] += (r.va_share[k] || 0); return [X(r.year), Y(cum[i])]; });
    const down = rows.map((r, i) => [X(r.year), Y(cum[i] - (r.va_share[k] || 0))]).reverse();
    let d = 'M' + up.map(p => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' L');
    d += ' L' + down.map(p => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' L') + ' Z';
    paths.push(`<path d="${d}" fill="${colors[idx]}" opacity="0.82"/>`);
  });
  let s = `<svg class="chart" viewBox="0 0 ${W} ${H}">`;
  [0, 25, 50, 75, 100].forEach(p => {
    s += `<text x="${L - 6}" y="${Y(p / 100) + 4}" font-size="11" fill="#5c6470" text-anchor="end">${p}%</text>`;
  });
  [x0, Math.round((x0 + x1) / 2), x1].forEach(xv => s += `<text x="${X(xv)}" y="${H - 8}" font-size="11" fill="#5c6470" text-anchor="middle">${xv}</text>`);
  s += paths.join('') + '</svg>';
  el.innerHTML = s;
}

/* ---------------- состояние ---------------- */
function paramsToSliders(p) {
  $('p_gA').value = (p.gA * 100).toFixed(1);
  $('p_inv').value = (p.inv_share * 100).toFixed(1);
  $('p_part').value = (p.part * 100).toFixed(1);
  $('p_pop').value = (p.pop_g * 100).toFixed(2);
  $('p_delta').value = (p.delta * 100).toFixed(1);
  $('p_imp').value = (p.imp_dep * 100).toFixed(0);
  syncLabels();
}
function slidersToParams(base) {
  const p = Object.assign({}, base);
  p.gA = +$('p_gA').value / 100;
  p.inv_share = +$('p_inv').value / 100;
  p.part = +$('p_part').value / 100;
  p.pop_g = +$('p_pop').value / 100;
  p.delta = +$('p_delta').value / 100;
  p.imp_dep = +$('p_imp').value / 100;
  return p;
}
function syncLabels() {
  $('v_gA').textContent = (+$('p_gA').value).toFixed(1);
  $('v_inv').textContent = (+$('p_inv').value).toFixed(1);
  $('v_part').textContent = (+$('p_part').value).toFixed(1);
  $('v_pop').textContent = (+$('p_pop').value).toFixed(2);
  $('v_delta').textContent = (+$('p_delta').value).toFixed(1);
  $('v_imp').textContent = (+$('p_imp').value).toFixed(0);
}

function drawScenButtons() {
  $('scenBtns').innerHTML = SCEN.map(s =>
    `<button class="sc ${s.key === curKey ? 'on' : ''}" data-k="${s.key}"><span class="dot" style="background:${s.color}"></span>${s.key} · ${esc(s.name)}</button>`).join('');
  document.querySelectorAll('#scenBtns button').forEach(b => b.onclick = () => selectScenario(b.dataset.k));
  $('cmpBtns').innerHTML = SCEN.map(s =>
    `<button class="sc ${cmpKeys.has(s.key) ? 'on' : ''}" data-c="${s.key}"><span class="dot" style="background:${s.color}"></span>${s.key}</button>`).join('');
  document.querySelectorAll('#cmpBtns button').forEach(b => b.onclick = () => {
    const k = b.dataset.c;
    if (cmpKeys.has(k)) { if (cmpKeys.size > 1) cmpKeys.delete(k); }
    else if (cmpKeys.size < 4) cmpKeys.add(k);
    drawScenButtons(); drawCompare();
  });
}

async function selectScenario(k) {
  curKey = k;
  const s = SCEN.find(x => x.key === k);
  $('scenDesc').textContent = s ? s.desc : '';
  paramsToSliders(s.params);
  drawScenButtons();
  const r = await fetch('api/run?scenario=' + k).then(r => r.json());
  curRows = r.rows;
  drawAll();
}

async function applyManual() {
  const base = SCEN.find(x => x.key === curKey).params;
  const p = slidersToParams(base);
  const r = await fetch('api/run', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scenario: curKey, params: { gA: p.gA, inv_share: p.inv_share, part: p.part, pop_g: p.pop_g, delta: p.delta, imp_dep: p.imp_dep } })
  }).then(r => r.json());
  curRows = r.rows;
  $('scenDesc').textContent = 'ручные параметры поверх сценария ' + curKey;
  drawAll();
}

/* ---------------- отрисовка ---------------- */
function histPoints(field, scale) {
  return HIST.map(h => [h.year, h[field] / (scale || 1)]);
}
function drawKpis() {
  const y = +$('year').value;
  $('yearLbl').textContent = y;
  const r = curRows.find(x => x.year === y) || curRows[curRows.length - 1];
  const base = curRows[0];
  const g = v => (v / B).toFixed(1);
  $('kpis').innerHTML = [
    ['Реальный ВВП, млрд долл.', fmt(r.gdp / B, 1)],
    ['ВВП на душу, тыс. долл.', fmt(r.gdp_per_capita / T, 1)],
    ['Производительность, тыс. долл.', fmt(r.productivity / T, 1)],
    ['Население, млн', fmt(r.pop / M, 2)],
    ['Рабочая сила, млн', fmt(r.lf / M, 2)],
    ['Долг, % ВВП', fmt(r.debt_pct, 0)],
    ['Оплата труда, млрд', fmt(r.labor_income / B, 1)],
    ['Рост ВВП к 2025, раз', fmt(r.gdp / base.gdp, 2)]
  ].map(k => `<div class="kpi"><div class="v">${k[1]}</div><div class="k">${k[0]}</div></div>`).join('');
}

function buildSeries(field, scale, includeHist) {
  const arr = [];
  if (includeHist) arr.push({ label: 'факт', color: '#16181d', points: histPoints(field, scale), w: 1.6 });
  arr.push({ label: SCEN.find(s => s.key === curKey).name, color: '#b91c1c', points: curRows.map(r => [r.year, r[field] / scale]) });
  cmpKeys.forEach(k => {
    if (k === curKey || !RUNS[k]) return;
    const s = SCEN.find(x => x.key === k);
    arr.push({ label: s.name, color: s.color, points: RUNS[k].rows.map(r => [r.year, r[field] / scale]), w: 1.4, dash: true });
  });
  return arr;
}

function drawCharts() {
  const s = SCEN.find(x => x.key === curKey);
  const lg = [{ label: 'факт 2005–2024', color: '#16181d' }, { label: esc(s.name) + ' (выбрано)', color: '#b91c1c' }];
  cmpKeys.forEach(k => { if (k !== curKey) lg.push({ label: SCEN.find(x => x.key === k).name, color: SCEN.find(x => x.key === k).color }); });
  $('legend').innerHTML = lg.map(x => `<span><i class="dot" style="background:${x.color}"></i>${x.label}</span>`).join('');

  lineChart($('c_gdp'), buildSeries('gdp', B, true), { x0: 2005 });
  lineChart($('c_pc'), buildSeries('gdp_per_capita', T, false), {});
  lineChart($('c_prod'), buildSeries('productivity', T, true), {});
  lineChart($('c_inv'), buildSeries('investment', B, true), { x0: 2005 });
  lineChart($('c_pop'), [
    { label: 'население', color: '#2563eb', points: curRows.map(r => [r.year, r.pop / M]) },
    { label: 'раб. сила', color: '#059669', points: curRows.map(r => [r.year, r.lf / M]) }
  ], {});
  lineChart($('c_dist'), [
    { label: 'оплата труда', color: '#059669', points: curRows.map(r => [r.year, r.labor_income / B]) },
    { label: 'прибыль', color: '#b91c1c', points: curRows.map(r => [r.year, r.profit / B]) }
  ], {});
  lineChart($('c_debt'), [{ label: 'долг', color: '#7c3aed', points: curRows.map(r => [r.year, r.debt_pct]) }], { y0: 0 });
  stackedArea($('c_va'), curRows, ['srv', 'ind', 'agri'], null, ['#93c5fd', '#fca5a5', '#86efac']);
}

function drawCompare() {
  const items = [];
  items.push({ key: curKey, label: curKey + (SCEN.find(s => s.key === curKey).name), color: '#b91c1c', rows: curRows, summary: summaryOf(curRows) });
  cmpKeys.forEach(k => { if (k !== curKey && RUNS[k]) items.push({ key: k, label: k + ' ' + SCEN.find(s => s.key === k).name, color: SCEN.find(s => s.key === k).color, rows: RUNS[k].rows, summary: RUNS[k].summary }); });
  const head = '<tr><th>Сценарий</th><th>ВВП-2050, млрд</th><th>ВВП на душу-2050, тыс.</th><th>Произв.-2050, тыс.</th><th>CAGR ВВП</th><th>Долг-2050, % ВВП</th><th>Оплата труда-2050, млрд</th></tr>';
  const body = items.map(it => {
    const r50 = it.rows.find(r => r.year === 2050);
    return `<tr><td><i class="dot" style="background:${it.color}"></i> ${esc(it.label)}</td>
      <td>${fmt(r50.gdp / B, 1)}</td><td>${fmt(r50.gdp_per_capita / T, 1)}</td><td>${fmt(r50.productivity / T, 1)}</td>
      <td>${fmt(it.summary.gdp_cagr * 100, 2)}%</td><td>${fmt(r50.debt_pct, 0)}</td><td>${fmt(r50.labor_income / B, 1)}</td></tr>`;
  }).join('');
  $('cmpTable').innerHTML = head + body;
}
function summaryOf(rows) {
  const a = rows[0], b = rows[rows.length - 1];
  return { gdp_cagr: Math.pow(b.gdp / a.gdp, 1 / (b.year - a.year)) - 1 };
}

function drawMeta() {
  $('disclaimer').textContent = META.disclaimer;
  const notes = META.assumption_notes || {};
  $('assumTable').innerHTML = '<tr><th>Параметр</th><th>Значение</th></tr>' + Object.keys(META.assumptions).map(k =>
    `<tr><td>${esc(notes[k] || k)}</td><td>${META.assumptions[k]}</td></tr>`).join('');
  const ser = META.sources.series;
  $('srcTable').innerHTML = '<tr><th>Показатель</th><th>Лет</th><th>Код МБ</th></tr>' + Object.keys(ser).map(k =>
    `<tr><td>${esc(META.series_names[k] || k)}</td><td>${ser[k].n} (${ser[k].years[0]}–${ser[k].years[1]})</td><td>${esc(ser[k].code)}</td></tr>`).join('');
  const bt = META.validation.backtest;
  $('btInfo').textContent = `Калибровка: ${bt.calibration}; проверка: ${bt.test}; ошибка MAPE ${bt.mape_pct.toFixed(2)}%; оценка TFP ${(bt.gA * 100).toFixed(2)}% в год.`;
  lineChart($('c_bt'), [
    { label: 'факт', color: '#16181d', points: META.validation.backtest_rows.map(r => [r.year, r.actual / B]), w: 2 },
    { label: 'модель', color: '#b91c1c', points: META.validation.backtest_rows.map(r => [r.year, r.sim / B]), w: 2, dash: true }
  ], { x0: 2016 });
}

function drawAll() { drawKpis(); drawCharts(); drawCompare(); }

async function init() {
  const [meta, hist, sc, all] = await Promise.all([
    fetch('api/meta').then(r => r.json()),
    fetch('api/history').then(r => r.json()),
    fetch('api/scenarios').then(r => r.json()),
    fetch('api/run_all').then(r => r.json())
  ]);
  META = meta; HIST = hist.years; SCEN = sc.scenarios;
  all.scenarios.forEach(s => { RUNS[s.scenario] = { rows: s.rows, summary: s.summary }; });
  drawMeta();
  $('scenDesc').textContent = SCEN[0].desc;
  paramsToSliders(SCEN[0].params);
  curRows = RUNS[curKey] ? RUNS[curKey].rows : [];
  drawScenButtons();
  drawAll();
  ['p_gA', 'p_inv', 'p_part', 'p_pop', 'p_delta', 'p_imp'].forEach(id => $(id).addEventListener('input', syncLabels));
  $('apply').onclick = applyManual;
  $('reset').onclick = () => selectScenario(curKey);
  $('year').oninput = () => { drawKpis(); };
}
init().catch(e => { document.body.insertAdjacentHTML('beforeend', '<p class="note">Ошибка загрузки: ' + e + '</p>'); });
