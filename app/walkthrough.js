/* Methodology walkthrough: a notebook-style account of how the model was built,
   with controls that recompute each chart in the browser. */
import {aduAdditional, middleAdditional, feesAdditional, statewide, proforma} from './walkthrough-model.js?v=20261211-officehours2';

/* The dashboard's scenario accents, plus quiet tones for context marks. */
const COLORS = {baseline: '#102c43', adu: '#315bff', middle: '#10b9d4', fees: '#ff705d', ref: '#7996a9', soft: '#d3dde4'};
/* Darker steps of the accents for text, as the dashboard uses. */
const INK = {baseline: '#102c43', adu: '#2447d9', middle: '#087f98', fees: '#c84f42'};
const W = 520;
const nf = new Intl.NumberFormat('en-US', {maximumFractionDigits: 0});
const num = value => nf.format(Math.round(value));
const usd = value => '$' + num(value);
const compact = value => Math.abs(value) >= 1000 ? `${+(value / 1000).toFixed(value >= 10000 ? 0 : 1)}k` : `${+value.toFixed(2)}`;
const percent = v => `${Math.round(v * 100)}%`;

/* Published ADU permits per detached home per year, percent (docs/MODEL_AND_ASSUMPTIONS.md). */
const ADU_PLACES = [
  ['Montgomery County, MD', 0.02, true],
  ['Massachusetts, first year', 0.08, true],
  ['Maine, second year (at least)', 0.10, true],
  ['Austin', 0.12, false],
  ['Bay Area and SoCal, year one*', 0.21, false],
  ['Portland', 0.37, false],
  ['Los Angeles', 1.18, false]
];

/* Statewide central additions at earlier stages of the model. */
const REVISIONS = [
  {key: 'adu', label: 'ADUs', steps: [['First placeholder', 12267]], why: 'Rate replaced with first-year uptake under Northeast laws, weighted by where a rented ADU pays, and applied only to lots measured to have room for one.'},
  {key: 'middle', label: 'Missing middle', steps: [['First placeholder', 21410], ['One Philadelphia rate for all homes', 43185]], why: 'The rowhouse rate was far above what reform cities saw on detached lots, so detached homes got their own rate. That is most of the drop; smaller input changes account for the rest.'},
  {key: 'fees', label: 'Fee cut', steps: [['First placeholder', 9288]], why: 'Replaced with county cost per new home and published supply elasticities, then applied to Pennsylvania’s actual fees instead of the $50,000 benchmark.'}
];

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

function svg(tag, attrs = {}, parent) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  parent?.appendChild(node);
  return node;
}

function text(parent, x, y, content, attrs = {}) {
  svg('text', {x, y, ...attrs}, parent).textContent = content;
}

function tip(node, content) {
  svg('title', {}, node).textContent = content;
}

function canvas(holder, height, label) {
  holder.replaceChildren();
  return svg('svg', {viewBox: `0 0 ${W} ${height}`, role: 'img', 'aria-label': label}, holder);
}

/* Horizontal bars; each row is {label, value, color, note, low, high, full}.
   With `stacked`, the label sits above its bar so long labels need no truncation. */
function bars(holder, rows, {max, format = compact, label, left = 168, marker, stacked = false} = {}) {
  const step = stacked ? 40 : 26;
  const root = canvas(holder, rows.length * step + 6, label);
  const top = max ?? Math.max(...rows.map(r => Math.max(r.value, r.high ?? 0))) * 1.1;
  const start = stacked ? 0 : left;
  const width = W - start - 78;
  const x = value => start + Math.max(0, Math.min(value, top)) / (top || 1) * width;
  rows.forEach((row, i) => {
    const y = i * step + 4;
    const barY = stacked ? y + 18 : y + 4;
    if (stacked) text(root, 0, y + 11, row.label, {class: 'wt-label'});
    else text(root, left - 12, y + 13, row.label, {'text-anchor': 'end', class: 'wt-label'});
    const bar = svg('rect', {x: start, y: barY, width: Math.max(x(row.value) - start, 1.5), height: 10, rx: 2, fill: row.color}, root);
    tip(bar, `${row.full ?? row.label}: ${row.note ?? format(row.value)}`);
    if (row.low != null) {
      svg('line', {x1: x(row.low), x2: x(row.high), y1: barY + 5, y2: barY + 5, class: 'wt-whisker'}, root);
      for (const end of [row.low, row.high]) svg('line', {x1: x(end), x2: x(end), y1: barY + 1, y2: barY + 9, class: 'wt-whisker'}, root);
    }
    text(root, x(Math.max(row.value, row.high ?? 0)) + 8, barY + 9, row.note ?? format(row.value), {class: 'wt-value'});
  });
  if (marker != null) svg('line', {x1: x(marker), x2: x(marker), y1: 0, y2: rows.length * step + 4, class: 'wt-marker'}, root);
}

function legend(items) {
  return el('div', {class: 'wt-legend'}, ...items.map(([color, label, line]) =>
    el('span', {}, el('i', {class: line ? `line ${line}` : '', style: `--swatch:${color}`}), label)));
}

/* A labelled slider; the returned reset restores the default. */
function slider(label, {min, max, step, value, format}, onInput) {
  const input = el('input', {type: 'range', min, max, step});
  const output = el('output');
  const set = v => { input.value = v; output.textContent = format(+input.value); };
  set(value);
  input.addEventListener('input', () => { output.textContent = format(+input.value); onInput(+input.value); });
  return {node: el('label', {class: 'wt-control'}, el('span', {}, label), output, input), reset: () => set(value)};
}

function controls(sliders, redraw, onReset, title = 'Try other values') {
  const reset = el('button', {type: 'button', class: 'wt-reset'}, 'Reset');
  reset.addEventListener('click', () => { sliders.forEach(s => s.reset()); onReset(); redraw(); });
  return el('div', {class: 'wt-controls'}, el('div', {class: 'wt-controls-head'}, el('span', {}, title), reset), ...sliders.map(s => s.node));
}

function select(label, options, value) {
  const node = el('select', {}, ...options.map(([v, text]) => el('option', {value: v}, text)));
  node.value = value;
  return {node, field: el('label', {class: 'wt-field'}, el('span', {}, label), node)};
}

/* One chapter: prose and controls on the left, figure cards on the right. */
function chapter(root, {index, kicker, title, accent, paragraphs, solo = false}) {
  const prose = el('div', {class: 'wt-text'},
    el('div', {class: 'story-chapter-index'}, index, el('span', {}, kicker)),
    el('h2', {}, title), ...paragraphs.map(p => typeof p === 'string' ? el('p', {}, p) : p));
  const figures = el('div', {class: 'wt-figures'});
  // Formulas, case tables and sources sit below the charts, across the chapter.
  const detail = el('div', {class: 'wt-detail'});
  const style = `--accent:${COLORS[accent] ?? COLORS.baseline};--accent-ink:${INK[accent] ?? INK.baseline}`;
  root.appendChild(el('section', {class: solo ? 'wt-chapter wt-solo' : 'wt-chapter', style}, prose, ...(solo ? [] : [figures, detail])));
  return {prose, figures, detail};
}

/* A formula line: what it computes, then its terms. */
const equation = (label, ...terms) => el('p', {class: 'method-equation'}, el('span', {}, label), ...terms.map(t => el('b', {}, t)));

/* A plain table; the first cell of each row is its header. */
function table(caption, head, rows, {numeric = false, footnote, className = 'method-results-table'} = {}) {
  const node = el('table', {class: numeric ? `method-table ${className}` : 'method-table'},
    el('caption', {}, caption),
    el('thead', {}, el('tr', {}, ...head.map(h => el('th', {scope: 'col'}, h)))),
    el('tbody', {}, ...rows.map(([first, ...cells]) => el('tr', {}, el('th', {scope: 'row'}, first), ...cells.map(c => el('td', {}, c))))));
  return el('div', {class: 'method-table-wrap'}, node, ...(footnote ? [el('p', {class: 'method-footnote'}, footnote)] : []));
}

/* A source line; items are text or [text, url]. */
const link = (label, href) => el('a', {href, target: '_blank', rel: 'noopener noreferrer'}, label);
function sources(lead, items) {
  const parts = [lead];
  items.forEach((item, i) => {
    if (i) parts.push(i === items.length - 1 && items.length > 2 ? '; and ' : '; ');
    parts.push(Array.isArray(item) ? link(...item) : item);
  });
  return el('p', {class: 'method-source'}, ...parts, '.');
}
const strong = text => el('strong', {}, text);
const p = (...parts) => el('p', {}, ...parts);
const round = (value, step) => num(Math.round(value / step) * step);

function card(parent, kicker, title, ...children) {
  const holder = el('div', {class: 'wt-chart'});
  parent.appendChild(el('figure', {class: 'wt-card'},
    el('div', {class: 'story-chart-kicker'}, el('span', {}, kicker)), el('h3', {}, title), ...children, holder));
  return holder;
}

const note = content => el('p', {class: 'wt-note'}, content);

function readout(caption) {
  const value = el('strong');
  const label = el('span', {}, caption);
  return {node: el('div', {class: 'wt-readout', 'aria-live': 'polite'}, value, label), value, label};
}

function revisions(root, records) {
  const {prose, figures} = chapter(root, {index: '00', kicker: 'HOW THE NUMBERS MOVED', title: 'From placeholders to evidence',
    paragraphs: ['The first version had a guess behind each reform. Each one has since been replaced by a rate taken from what happened somewhere real.',
      'The chart compares statewide five-year additions then and now; today’s figures are net homes, which also lowers them by about a fifth for ADUs and fees. The chapters below show what changed each number, and let you change it again.']});
  prose.append(...REVISIONS.map(item => el('p', {class: 'wt-aside'}, el('b', {}, `${item.label}. `), item.why)));
  const holder = card(figures, 'STATEWIDE ADDITIONS · FIVE YEARS', 'Earlier estimates and today’s model',
    legend([[COLORS.soft, 'Earlier versions'], [COLORS.adu, 'ADUs'], [COLORS.middle, 'Missing middle'], [COLORS.fees, 'Fee cut']]));
  const rows = REVISIONS.flatMap(item => {
    const now = records.reduce((sum, r) => sum + r[item.key], 0);
    return [...item.steps.map(([label, value]) => ({label: `${item.label}: ${label.charAt(0).toLowerCase()}${label.slice(1)}`, value, color: COLORS.soft, note: num(value)})),
      {label: `${item.label}: model today`, value: now, color: COLORS[item.key], note: num(now)}];
  });
  bars(holder, rows, {max: 48000, stacked: true, label: 'Earlier and current statewide estimates'});
}

function baseline(root, history, backtest, records, meta) {
  const total = records.reduce((sum, r) => sum + r.baselinePermits, 0);
  const {prose, figures, detail} = chapter(root, {index: '01', kicker: 'THE BASELINE', title: 'One recent pace, held constant', accent: 'baseline',
    paragraphs: [p('For each county, we average annual U.S. Census Building Permits Survey units from 2022 through 2025 and extend that pace for five years. Summed across all 67 counties, the result is ', strong(`${num(total)} permits`), ' for 2027–2031, which we report as about ', strong(`${round(meta.netHomes.baseline, 1000)} net homes`), ' (below). Which years count as recent changes the answer.'),
      'The baseline begins in 2022 because Philadelphia recorded 25,257 permits in 2021 ahead of a change to its tax abatement; including that unusual rush would have made the recent pace look higher than it was.']});
  const first = history[0].year, last = history.at(-1).year;
  const state = {from: 2022, to: 2025};
  const out = readout('permits over five years');
  const holder = card(figures, 'CENSUS BUILDING PERMITS · PENNSYLVANIA', 'Permitted homes by year',
    legend([[COLORS.baseline, 'Years averaged'], [COLORS.soft, 'Other years'], [COLORS.baseline, 'Average', 'dashed']]));
  const draw = () => {
    const low = Math.min(state.from, state.to), high = Math.max(state.from, state.to);
    const window = history.filter(r => r.year >= low && r.year <= high);
    const mean = window.reduce((sum, r) => sum + r.units, 0) / window.length;
    out.value.textContent = num(mean * 5);
    out.label.textContent = `permits over five years, at the ${low}–${high} average of ${num(mean)} a year`;
    const root_ = canvas(holder, 200, 'Pennsylvania permitted units by year');
    const top = Math.max(...history.map(r => r.units));
    const step = (W - 40) / history.length;
    const y = v => 172 - v / top * 160;
    for (let v = 10000; v <= top; v += 10000) {
      svg('line', {x1: 36, x2: W, y1: y(v), y2: y(v), class: 'wt-grid'}, root_);
      text(root_, 30, y(v) + 4, compact(v), {'text-anchor': 'end', class: 'wt-axis'});
    }
    history.forEach((r, i) => {
      const bar = svg('rect', {x: 40 + i * step + 1, y: y(r.units), width: step - 2, height: 172 - y(r.units), rx: 1.5,
        fill: r.year >= low && r.year <= high ? COLORS.baseline : COLORS.soft}, root_);
      tip(bar, `${r.year}: ${num(r.units)} units`);
      if (r.year % 5 === 0) text(root_, 40 + i * step + step / 2, 190, r.year, {'text-anchor': 'middle', class: 'wt-axis'});
    });
    svg('line', {x1: 36, x2: W, y1: y(mean), y2: y(mean), class: 'wt-marker'}, root_);
  };
  const year = v => String(v);
  const sliders = [
    slider('First year', {min: first, max: last, step: 1, value: 2022, format: year}, v => { state.from = v; draw(); }),
    slider('Last year', {min: first, max: last, step: 1, value: 2025, format: year}, v => { state.to = v; draw(); })
  ];
  const {baselineRange: band, netHomes} = meta;
  prose.append(out.node, controls(sliders, draw, () => Object.assign(state, {from: 2022, to: 2025}), 'Change the years averaged'),
    note('The dashboard’s baseline rounds county by county, so it can differ from this statewide figure by a few homes.'));
  detail.append(
    equation('Mean annual county permits, 2022–2025', '× 5 years', `= ${num(total)}`),
    p('Census county totals include published estimates and imputations, and the four-year average is a transparent reference rather than a trend forecast.'),
    p(`To see how much this method can miss, we replayed it from every year between ${backtest.origins[0]} and ${backtest.origins[1]} (second chart). At the 10th–90th percentiles, actual totals ranged from ${band.lowRatio.toFixed(2)} to ${band.highRatio.toFixed(2)} times the estimate, which would put today’s baseline between `, strong(`about ${round(band.low, 1000)} and ${round(band.high, 1000)} net homes`), `; the typical historical miss was ${Math.round(band.medianMiss * 100)}%, so this range describes past errors rather than probabilities.`),
    p(`Because permits measure authorizations rather than completed homes, comparing permit counts with decennial housing-stock changes suggests each permit adds about ${netHomes.perPermit} net homes statewide after demolitions and projects that never get built, putting the central baseline near `, strong(`${round(netHomes.baseline, 1000)} net homes`), '. Every result on this page and the dashboard uses that measure.'),
    sources('Source: ', [['U.S. Census Building Permits Survey', 'https://www.census.gov/construction/bps/'], 'historical back-test and net-home calculation in the project model']));
  draw();

  const test = backtest.statewide;
  const inside = test.by_origin.filter(r => r.actual / r.forecast >= test.low_ratio && r.actual / r.forecast <= test.high_ratio).length;
  const testChart = card(figures, `BACK-TEST · ${backtest.origins[0]} TO ${backtest.origins[1]}`, 'How wrong has this method been?',
    el('p', {class: 'story-chart-deck'}, `Each point compares the five-year forecast made that year with what was then permitted. In ${inside} of ${test.by_origin.length} years the actual total was between ${test.low_ratio.toFixed(2)} and ${test.high_ratio.toFixed(2)} times the forecast.`),
    legend([[COLORS.ref, 'Forecast', 'dashed'], [COLORS.baseline, 'Actually permitted', 'solid']]));
  const root_ = canvas(testChart, 200, 'Five-year forecast against actual permits by forecast year');
  const top = Math.max(...test.by_origin.flatMap(r => [r.forecast, r.actual]));
  const x = i => 48 + i * (W - 60) / (test.by_origin.length - 1);
  const y = v => 172 - v / top * 160;
  for (let v = 50000; v <= top; v += 50000) {
    svg('line', {x1: 36, x2: W, y1: y(v), y2: y(v), class: 'wt-grid'}, root_);
    text(root_, 30, y(v) + 4, compact(v), {'text-anchor': 'end', class: 'wt-axis'});
  }
  for (const [key, color, dash] of [['forecast', COLORS.ref, '5 4'], ['actual', COLORS.baseline, '']]) {
    svg('polyline', {points: test.by_origin.map((r, i) => `${x(i)},${y(r[key])}`).join(' '), fill: 'none', stroke: color, 'stroke-width': 2, 'stroke-dasharray': dash}, root_);
    test.by_origin.forEach((r, i) => tip(svg('circle', {cx: x(i), cy: y(r[key]), r: 3.5, fill: color, stroke: '#fff', 'stroke-width': 1.5}, root_), `From ${r.origin}: forecast ${num(r.forecast)}, actual ${num(r.actual)}`));
  }
  test.by_origin.forEach((r, i) => { if (i % 3 === 0) text(root_, x(i), 190, r.origin, {'text-anchor': 'middle', class: 'wt-axis'}); });
}

function whatCounts(root) {
  const {prose} = chapter(root, {index: '02', kicker: 'WHAT COUNTS', title: 'Every result is a change in the housing stock', solo: true,
    paragraphs: ['Permits and conversions measure different things, so we report every scenario in the same unit: net homes added to Pennsylvania’s housing stock over five years. That makes the baseline and the three reforms directly comparable.']});
  prose.append(el('dl', {class: 'method-measure-list'},
    el('div', {}, el('dt', {}, 'Baseline, ADUs, fee cut'), el('dd', {}, 'Permitted new homes × 0.82, the statewide net homes per permit from decennial census counts (some permits are never built, others replace demolished homes).')),
    el('div', {}, el('dt', {}, 'Missing middle'), el('dd', {}, 'Homes added on a lot net of the house already there: 1.4 per rowhouse conversion, 2.2 per detached lot.'))),
    p('Missing middle is not scaled by 0.82: its evidence already counts homes net of the existing house, and applying the ratio again would subtract demolitions twice. Conversions are kept because legalization can add homes without replacing the building; the Census permit survey does not record them, which is why we compare stock rather than permits.'));
}

function feasibility(root, records, inputs, types, ledger, values) {
  const {prose, figures} = chapter(root, {index: '03', kicker: 'DOES IT PENCIL?', title: 'Is a new home worth more than it costs to build?', accent: 'baseline',
    paragraphs: ['For one typical site in each county we add up construction, soft costs, fees and land, then compare that with what the finished home would be worth. A project pays when its margin covers the builder’s required profit.',
      'This calculation scales the reforms between counties and prices each new home for the fee scenario.']});
  const defaults = Object.fromEntries(Object.entries(ledger).map(([key, entry]) => [key, entry.value]));
  defaults.fee_per_unit = values.development_fee_per_unit;
  const p = {...defaults};
  const counties = records.map(r => ({...r, ...inputs[r.id]})).sort((a, b) => a.name.localeCompare(b.name));
  let selected = counties.find(c => c.name === 'Montgomery') ?? counties[0];
  const picker = select('County', counties.map(c => [c.id, `${c.name} County`]), selected.id);
  const parts = [['hard', 'Construction', '#39596f'], ['soft', 'Soft costs', '#8aa3b4'], ['fees', 'Fees', COLORS.fees], ['land', 'Land', '#c9d6de']];
  const title = el('span');
  const costChart = card(figures, 'COST AND VALUE PER HOME', title,
    legend([...parts.map(([, label, color]) => [color, label]), [COLORS.baseline, 'Value when finished', 'tick']]));
  const out = readout('more county and building type combinations pay when the fee is halved');
  const countChart = card(figures, 'COUNTIES WHERE EACH TYPE PAYS · OF 67', 'Before and after halving the fee',
    legend([[COLORS.ref, 'Today’s fees'], [COLORS.fees, 'Fees halved']]));
  const draw = () => {
    title.textContent = `${selected.name} County, one typical site`;
    const rows = Object.entries(types).map(([name, type]) => ({name, ...proforma(selected, name, type, p)}));
    const root_ = canvas(costChart, rows.length * 36 + 4, `Cost and value per home in ${selected.name} County`);
    const top = Math.max(...rows.flatMap(r => [r.totalCost / r.units, r.value / r.units])) * 1.02;
    const left = 92, width = W - left - 120;
    rows.forEach((row, i) => {
      const y = i * 36 + 6;
      let x = left;
      text(root_, left - 12, y + 13, row.name, {'text-anchor': 'end', class: 'wt-label'});
      for (const [key, label, color] of parts) {
        const w = row[key] / row.units / top * width;
        if (w <= 0) continue;
        tip(svg('rect', {x, y: y + 3, width: Math.max(w - 1.5, 1), height: 12, fill: color}, root_), `${label}: ${usd(row[key] / row.units)} per home`);
        x += w;
      }
      const worth = left + row.value / row.units / top * width;
      tip(svg('line', {x1: worth, x2: worth, y1: y - 1, y2: y + 19, class: 'wt-worth'}, root_), `Value: ${usd(row.value / row.units)} per home`);
      const verdict = row.status === 'viable' ? 'pays' : row.status === 'marginal' ? 'marginal' : 'does not pay';
      text(root_, W, y + 13, `${verdict} · ${Math.round(row.margin * 100)}%`, {'text-anchor': 'end', class: `wt-value wt-${row.status}`});
    });
    const counts = Object.entries(types).map(([name, type]) => {
      const viable = cut => counties.filter(c => proforma(c, name, type, p, cut).status === 'viable').length;
      return {name, today: viable(0), cut: viable(values.development_fee_reduction)};
    });
    dumbbell(countChart, counts);
    out.value.textContent = `+${counts.reduce((sum, c) => sum + c.cut - c.today, 0)}`;
  };
  picker.node.addEventListener('change', () => { selected = counties.find(c => c.id === picker.node.value); draw(); });
  const set = (key, label, min, max, step, format) => slider(label, {min, max, step, value: defaults[key], format}, v => { p[key] = v; draw(); });
  const sliders = [
    set('hard_cost_psf', 'Construction cost per sq ft', 100, 250, 5, usd),
    set('fee_per_unit', 'Fee per home today', 0, 80000, 1000, usd),
    set('land_share', 'Land, share of home value', 0.05, 0.4, 0.01, percent),
    set('sale_premium', 'New-home price premium', 1.2, 2.2, 0.05, v => `${v.toFixed(2)}×`),
    set('profit', 'Required builder profit', 0.05, 0.25, 0.01, percent)
  ];
  prose.append(picker.field, out.node, controls(sliders, draw, () => Object.assign(p, defaults), 'Change the cost assumptions'),
    note('These sliders explore the calculation only and do not change the dashboard. As a check, we ranked counties by the share of duplex sites that pay and compared that with where 2–4 unit buildings were permitted in 2015–2025. It matched less well than home value alone (rank correlation 0.44 against 0.50), so read it as an explanation, not a forecast.'));
  draw();
}

/* Counties where each type pays, today and with the fee halved, joined by a line. */
function dumbbell(holder, rows) {
  const root = canvas(holder, rows.length * 28 + 26, 'Counties where each building type pays, before and after the fee cut');
  const left = 92, width = W - left - 30;
  const x = v => left + v / 67 * width;
  for (const v of [0, 20, 40, 60]) {
    svg('line', {x1: x(v), x2: x(v), y1: 0, y2: rows.length * 28, class: 'wt-grid'}, root);
    text(root, x(v), rows.length * 28 + 16, v, {'text-anchor': 'middle', class: 'wt-axis'});
  }
  rows.forEach((row, i) => {
    const y = i * 28 + 14;
    text(root, left - 12, y + 4, row.name, {'text-anchor': 'end', class: 'wt-label'});
    svg('line', {x1: x(row.today), x2: x(row.cut), y1: y, y2: y, stroke: COLORS.soft, 'stroke-width': 3}, root);
    tip(svg('circle', {cx: x(row.today), cy: y, r: 5, fill: COLORS.ref, stroke: '#fff', 'stroke-width': 1.5}, root), `${row.name}, today’s fees: ${row.today}`);
    tip(svg('circle', {cx: x(row.cut), cy: y, r: 5, fill: COLORS.fees, stroke: '#fff', 'stroke-width': 1.5}, root), `${row.name}, fees halved: ${row.cut}`);
    text(root, x(row.cut) + 10, y + 4, row.cut === row.today ? `${row.cut}` : `${row.today} → ${row.cut}`, {class: 'wt-value'});
  });
}

/* A scenario's sliders, a big-number readout and a comparison with the model's range. */
function explorer(prose, figures, records, values, key, formula, specs, title) {
  const a = {...values};
  const out = readout('additional homes statewide over five years');
  const model = records.reduce((sum, r) => sum + r[key], 0);
  const low = records.reduce((sum, r) => sum + r[`${key}Low`], 0);
  const high = records.reduce((sum, r) => sum + r[`${key}High`], 0);
  const holder = card(figures, 'STATEWIDE ADDITIONS · FIVE YEARS', 'Your settings against the model',
    legend([[COLORS[key], 'Your settings'], [COLORS.soft, 'Model central'], [COLORS.baseline, 'Model low to high', 'solid']]));
  const draw = () => {
    const total = statewide(records, formula, a);
    out.value.textContent = `+${num(total)}`;
    bars(holder, [
      {label: 'Your settings', value: total, color: COLORS[key], note: num(total)},
      {label: 'Model', value: model, low, high, color: COLORS.soft, note: `${num(model)} (${compact(low)}–${compact(high)})`}
    ], {left: 96, max: Math.max(high, total) * 1.2, label: 'Statewide additions with your settings against the model'});
  };
  const sliders = specs.map(([name, label, min, max, step, format]) =>
    slider(label, {min, max, step, value: values[name], format}, v => { a[name] = v; draw(); }));
  prose.append(out.node, controls(sliders, draw, () => Object.assign(a, values), title));
  draw();
}

/* How lot room was measured: the method, every measured county, the checks and sources. */
function aduLotsDetail(records, lots) {
  const pct = v => `${Math.round(v * 100)}%`;
  const name = Object.fromEntries(records.map(r => [r.id, r.name]));
  const m = lots.montgomery_check, f = lots.fit, rule = lots.rule;
  const fitted = records.filter(r => !r.aduLotMeasured).map(r => r.aduLotShare);
  return [
    p(`How lot room is measured. In Bucks, Chester, Delaware and Montgomery counties we take each county’s parcel polygons and Microsoft’s building footprints and match every footprint to the parcel that contains its center. Rowhouses and twins often appear as one footprint across several lots; when a footprint covers the centers of two or more parcels, its area is split equally among them. A parcel counts as a single-family lot when it holds one to four buildings, the largest between ${num(rule.house_sqft[0])} and ${num(rule.house_sqft[1])} sq ft (a house, not a garage or a warehouse), on less than 5 acres; in Chester and Montgomery, which mark residential parcels, it must also be one. Philadelphia and Allegheny publish lot area and living area for every home, so there we estimate the footprint as living area divided by stories. Open area is lot area minus footprint; a lot has room when ${num(rule.open_sqft)} sq ft or more is open.`),
    table('Single-family lots with room for an ADU, measured counties', ['County', 'Single-family lots', 'Median lot', 'Median share covered', 'Lots with room', 'Method'],
      Object.entries(lots.counties).map(([fips, c]) => [name[fips], num(c.sf_lots), `${num(c.median_lot_sqft)} sq ft`, pct(c.coverage_median), pct(c.share_room_for_adu), c.method]),
      {numeric: true}),
    p(`Checks. Montgomery County records both footprints and living area, so it tests the two methods against each other: on ${num(m.lots_compared)} lots, footprints give ${pct(m.share_room_footprints)} with room and living area ${pct(m.share_room_living_area_proxy)}. Our single-family rule finds ${pct(m.rule_finds_recorded)} of the lots the county records as one living unit, and ${pct(m.rule_lots_recorded)} of the lots it picks are such lots. For the other 61 counties the share with room is ${f.intercept.toFixed(2)} − ${Math.abs(f.slope).toFixed(2)} × the attached share of single-family homes, fitted to the six counties above (largest miss ${Math.round(f.max_abs_residual * 100)} points) and capped at 100%; it gives ${pct(Math.min(...fitted))} to ${pct(Math.max(...fitted))} across those counties.`),
    p('Limits. Footprints come from aerial imagery and miss or merge some buildings; splitting a merged rowhouse footprint equally assumes equal lots. 1,200 sq ft of open land is a physical test, not a legal one: setbacks, easements, slopes and where the open land sits on the lot also decide whether a unit fits. Six counties cover the state’s two largest cities and its suburbs but no small city or rural county, which the fitted line has to stand in for.'),
    sources('Sources: ', [['Microsoft Global ML Building Footprints (ODbL)', 'https://github.com/microsoft/GlobalMLBuildingFootprints'], ['Bucks, Chester and Montgomery county parcels via PASDA', 'https://www.pasda.psu.edu/'], ['Delaware County parcels', 'https://gis.delcopa.gov/arcgis/rest/services/AssessmentViewers/Parcels/MapServer'], ['Philadelphia property assessments', 'https://opendataphilly.org/datasets/philadelphia-properties-and-current-assessments/'], ['Allegheny County assessments', 'https://data.wprdc.org/dataset/property-assessments'], 'computed in model/scripts/calibrate_adu_lots.py']),
    el('p', {class: 'method-source'}, 'Building footprints: Microsoft Global ML Building Footprints, © Microsoft, made available under the Open Database License (ODbL) 1.0.')
  ];
}

/* Which single-family lots have room for a detached ADU, and how Pennsylvania compares
   with the places whose uptake rates we borrow. */
function aduLots(prose, figures, records, lots) {
  const pct = v => `${Math.round(v * 100)}%`;
  const name = Object.fromEntries(records.map(r => [r.id, r.name]));
  const measured = Object.entries(lots.counties).sort((a, b) => a[1].share_room_for_adu - b[1].share_room_for_adu);
  const card_ = card(figures, `SINGLE-FAMILY LOTS WITH ${num(lots.rule.open_sqft)} SQ FT OR MORE OPEN`, 'Who has room for a backyard unit',
    el('p', {class: 'story-chart-deck'}, 'Share of lots with room · median lot size'));
  bars(card_, measured.map(([fips, c]) => ({label: name[fips], value: c.share_room_for_adu * 100, color: COLORS.adu,
    note: `${pct(c.share_room_for_adu)} · ${num(c.median_lot_sqft)} sq ft`})),
    {left: 110, max: 100, label: 'Share of single-family lots with room for an ADU, percent'});
  const f = lots.fit, m = lots.montgomery_check, places = lots.comparison_places;
  prose.append(
    p(`An ADU needs open land. We measured it: for every single-family lot in six counties, the lot area minus what its buildings cover. A lot has room when at least ${num(lots.rule.open_sqft)} sq ft stays open, enough for a 600 sq ft unit and the space around it. In Philadelphia’s rowhouse blocks buildings cover about half of a typical lot and `, strong(`${pct(lots.counties['42101'].share_room_for_adu)} of lots have room`), `; in the suburbs, where the median lot is ${num(lots.counties['42091'].median_lot_sqft)} sq ft in Montgomery County and buildings cover about a sixth of it, four in five or more do.`),
    p(`For the other 61 counties we use the line through the six measured ones: the share with room falls as more of a county’s single-family homes are attached (share = ${f.intercept.toFixed(2)} ${f.slope < 0 ? '−' : '+'} ${Math.abs(f.slope).toFixed(2)} × attached share; no measured county is more than ${Math.round(f.max_abs_residual * 100)} points off the line). Montgomery County records both building footprints and living area, and the two give the same answer (${pct(m.share_room_footprints)} and ${pct(m.share_room_living_area_proxy)} of ${num(m.lots_compared)} lots).`),
    table('What is different about Pennsylvania', ['Place', 'Single-family homes attached', 'Homes built before 1980', 'Median rent', 'Median home value'],
      Object.entries(places).map(([place, v]) => [place, pct(v.attached_share_of_sf), pct(v.built_before_1980), usd(v.median_gross_rent), usd(Math.round(v.median_home_value / 1000) * 1000)]),
      {numeric: true, footnote: 'ACS 2020–2024. Pennsylvania’s housing is as old as Massachusetts’ and its rents are close to Maine’s, but a quarter of its single-family homes are attached, far more than in the places the uptake rates come from. Measuring lot room handles that difference; the county market factor handles rents and values.'}));
}

function adu(root, records, values, ranges, lots) {
  const {prose, figures, detail} = chapter(root, {index: '04', kicker: 'ACCESSORY DWELLING UNITS', title: 'How many owners would build one?', accent: 'adu',
    paragraphs: ['We compare annual ADU permits with the number of existing single-family detached homes in each place, using the same 2020–2024 American Community Survey denominator.',
      'Northeast and Mid-Atlantic places provide the closest available match for Pennsylvania’s housing age, climate, rents and policy setting, while much higher-uptake West Coast cities face different construction costs and market conditions. We use the Northeast rates.']});
  const peers = card(figures, 'ADU PERMITS PER DETACHED HOME · % A YEAR', 'Uptake where similar laws passed',
    legend([[COLORS.adu, 'Northeast and Mid-Atlantic'], [COLORS.soft, 'Elsewhere'], [COLORS.baseline, 'Model central rate', 'dashed']]));
  bars(peers, ADU_PLACES.map(([label, value, used]) => ({label, value, color: used ? COLORS.adu : COLORS.soft, note: `${value.toFixed(2)}%`})),
    {left: 184, max: 1.3, label: 'ADU permits per detached home per year, percent', marker: values.adu_uptake_per_year * 100});
  peers.after(note(`The model’s central rate is ${(values.adu_uptake_per_year * 100).toFixed(2)}%; the high case, 0.20%, sits between Austin and the Bay Area and Southern California. *That rate counts single family parcels, not detached homes.`));
  explorer(prose, figures, records, values, 'adu', aduAdditional, [
    ['adu_uptake_per_year', 'Eligible homes adding an ADU each year', 0.0001, 0.012, 0.0001, v => `${(v * 100).toFixed(2)}%`]
  ], 'Change the uptake');
  aduLots(prose, figures, records, lots);
  const lotDetail = aduLotsDetail(records, lots);
  const totals = ['Low', '', 'High'].map(b => num(records.reduce((sum, r) => sum + r[`adu${b}`], 0)));
  const rate = v => `${(v * 100).toFixed(2)}%`;
  const {aduRange} = ranges;
  detail.append(...lotDetail);
  detail.append(
    table('Annual ADU uptake used in the dashboard', ['Case', 'Rate a year', 'Evidence', 'Five years'], [
      ['Low', rate(aduRange.low.adu_uptake_per_year), 'Montgomery County, Maryland, where parking and setback rules remained.', totals[0]],
      ['Central', rate(values.adu_uptake_per_year), 'Massachusetts in the first year of its 2025 statewide law.', totals[1]],
      ['High', rate(aduRange.high.adu_uptake_per_year), 'Faster uptake, between Austin’s 0.12% and the 0.21% first-year rate for Bay Area and Southern California parcels, assuming strong local values and active support.', totals[2]]
    ]),
    p('Using a common denominator makes the rates easier to compare, but differences in policy design and permit reporting remain. The low case reflects rules that constrain production, and the high case tests what could happen with favorable economics and practical support such as preapproved plans or loans. None is treated as a direct forecast for Pennsylvania.'),
    p('Pennsylvania’s permit data cannot yet establish an ADU uptake rate: Census totals include qualifying new structures but omit units created through additions, alterations or conversions. A 2022–2025 keyword search of Philadelphia records found six Residential Building and 14 Zoning permit numbers matching ADU-related terms; all six building records were classified as additions or alterations, and some records may describe the same project. Pittsburgh’s broader ordinance took effect only in October 2026, leaving too little history to estimate local uptake reliably.'),
    equation('ADU additions', 'single-family homes × share of lots with room', '× annual uptake × county factor × 4 effective years × 0.82 net homes per permit'),
    p('The first two years run at half rate, leaving four full-rate equivalents. For each county, a rental pro forma (chapter 03) estimates the share of sites where a 600-square-foot ADU can earn a normal return; we compare that share with the statewide average, weighted by eligible homes, to shift the statewide total toward stronger markets without changing it. A floor based on the 0.02% rate in Montgomery County, Maryland, keeps every county at a quarter of the central rate or more; the weakest come out near 0.3.'),
    sources('Sources: ', [['Montgomery County permit counts', 'https://montgomerycountymd.granicus.com/MetaViewer.php?meta_id=217753&view_id=169#page=18'], ['Massachusetts ADU survey', 'https://www.mass.gov/info-details/accessory-dwelling-units'], ['California ADU study', 'https://furmancenter.org/files/Evaluating_California’s_Accessory_Dwelling_Unit_Reforms_508.pdf'], ['Austin permit data', 'https://data.austintexas.gov/Building-and-Development/New-Residential-Units-Summary-by-Zip-Code-and-Type/pm3h-84dq'], ['Census reporting instructions', 'https://www.census.gov/construction/bps/pdf/c404_06142024_sample_final.pdf#page=2'], ['Pennsylvania construction reporting form', 'https://appssyst.dced.pa.gov/UCC/'], ['the Philadelphia permit feed', 'https://cityofphiladelphia.carto.com/u/phl/tables/permits/public']]));
}

function sfOnlyCheck(check) {
  const phl = check.philadelphia, out = check.outside_philadelphia;
  const pct = v => `${Math.round(v * 100)}%`;
  return el('div', {},
    p(`To check whether that is a stretch, we compared it with what the Census already reports: the American Community Survey asks what kind of building each household lives in. In Philadelphia, where both are measured, homes in 2–4 unit buildings are ${pct(phl.share_2_4)} of the stock and ${pct(1 - phl.measured_sf_only_share)} of single-family lots are in districts that allow 2 or more homes, nearly one for one. Applying the same ratio to each county’s structure mix implies that `, strong(`${pct(out.implied_share)} of the ${num(Math.round(out.sf_homes / 1000) * 1000)} single-family homes outside Philadelphia`), ' sit on single-family-only lots, against the 100% we assume. The assumption tracks the Census totals to within about 8%; it overstates most in older towns and small cities where duplexes are common.'),
    table('Single-family-only lots implied by the ACS structure mix', ['County type', 'Counties', 'Homes in 2–4 unit buildings', 'Implied single-family-only share'],
      Object.entries(check.by_county_type).map(([name, t]) => [name, num(t.counties), pct(t.share_2_4), pct(t.implied_sf_only_share)]),
      {numeric: true, footnote: 'A consistency check, not a measurement: existing duplexes can predate zoning, and zoning can allow duplexes where none were built. Computed in model/scripts/check_sf_only_share.py.'}));
}

function middle(root, records, values, philadelphia, benchmarks, ranges, evidence) {
  const {prose, figures, detail} = chapter(root, {index: '05', kicker: 'MISSING MIDDLE', title: 'How often does a lot add homes once it is legal?', accent: 'middle',
    paragraphs: ['Philadelphia has similar rowhouse blocks zoned for one home (RSA-5) and for two or more (RM-1). The gap between their conversion rates is our estimate of what legalizing does.',
      'Portland and Minneapolis saw far fewer projects on detached-house lots. Rowhouse conversions need no land and little construction, so the Philadelphia rate applies to attached homes and the two cities’ rate to detached homes.']});
  const phl = card(figures, 'PHILADELPHIA · PER 1,000 SINGLE FAMILY LOTS A YEAR', 'Conversions by zoning district',
    legend([[COLORS.middle, 'Two or more homes legal (RM-1)'], [COLORS.soft, 'One home only (RSA-5)']]));
  bars(phl, Object.values(philadelphia.windows).flatMap(w => [
    {label: `RM-1, ${w.years.join('–')}`, value: w.legal_RM1.per_1k_per_year, color: COLORS.middle, note: w.legal_RM1.per_1k_per_year.toFixed(2)},
    {label: `RSA-5, ${w.years.join('–')}`, value: w.control_RSA5.per_1k_per_year, color: COLORS.soft, note: w.control_RSA5.per_1k_per_year.toFixed(2)}
  ]), {left: 110, max: 3.2, label: 'Philadelphia conversion rates by zoning district'});
  const cities = card(figures, 'PROJECTS PER 1,000 SINGLE FAMILY HOMES A YEAR', 'Philadelphia against cities that legalized',
    legend([[COLORS.middle, 'Used for attached homes'], [COLORS.ref, 'Used for detached homes']]));
  bars(cities, [
    {label: 'Philadelphia effect', value: philadelphia.windows.recent.effect_per_1k_per_year, color: COLORS.middle},
    ...benchmarks.places.map(place => ({label: place.place, value: place.sites_per_1k_per_year, color: COLORS.ref}))
  ].map(r => ({...r, note: r.value.toFixed(2)})), {left: 130, max: 3.2, label: 'Projects per 1,000 single family homes a year'});
  const times = v => `${v.toFixed(1)}×`;
  explorer(prose, figures, records, values, 'middle', middleAdditional, [
    ['missing_middle_effect_per_1k_per_year', 'Attached: conversions per 1,000 a year', 0, 5, 0.1, v => v.toFixed(1)],
    ['missing_middle_detached_sites_per_1k_per_year', 'Detached: projects per 1,000 a year', 0, 2.4, 0.01, v => v.toFixed(2)],
    ['missing_middle_market_factor_cap', 'Strongest market, relative to Philadelphia', 0.5, 2, 0.1, times],
    ['missing_middle_eligible_share', 'Single-family-only lots outside Philadelphia', 0.5, 1, 0.05, percent]
  ], 'Change the rates');
  prose.append(note('Set the detached rate to 2.4 to apply the rowhouse rate to detached lots too. The total lands above the 43,185 in chapter 00, partly because each detached lot still adds 2.2 homes, not the 1.4 of a rowhouse conversion.'));
  const recent = philadelphia.windows.recent.legal_RM1;
  const {missingMiddleRange: range} = ranges;
  const totals = ['Low', '', 'High'].map(b => num(records.reduce((sum, r) => sum + r[`middle${b}`], 0)));
  const rate = v => `${v} / 1,000`;
  const row = (name, a, total) => [name, rate(a.missing_middle_effect_per_1k_per_year), rate(a.missing_middle_detached_sites_per_1k_per_year),
    `${a.missing_middle_market_factor_cap}×`, `${Math.round(a.missing_middle_eligible_share * 100)}%${a.missing_middle_eligible_share === 1 ? '*' : ''}`, total];
  detail.append(
    p(`Between 2019 and 2025, single-family lots converted at about 2.7 per 1,000 lots a year in RM-1 and 0.27 in RSA-5; subtracting the restricted-district rate leaves `, strong(`${values.missing_middle_effect_per_1k_per_year} additional conversions per 1,000 lots a year`), ` for the central case. Across ${num(recent.conversions)} conversions, the records show ${num(recent.net_added_homes)} net homes, or about `, strong(`${values.missing_middle_net_units_per_conversion} homes added per conversion`), '.'),
    p('Detached homes use a different comparison because building on a single-family lot takes more work than dividing a rowhouse. Portland and Minneapolis saw about 0.46 and 0.09 projects per 1,000 single-family homes a year after allowing more units, so their mean, ', strong(String(values.missing_middle_detached_sites_per_1k_per_year)), `, anchors the central rate; each project is assumed to add ${values.missing_middle_detached_net_units_per_site} net homes after subtracting the existing house.`),
    equation('Added homes', '(attached × 2.4 × 1.4 + detached × 0.27 × 2.2) ÷ 1,000', '× eligible share × county factor × 4 effective years'),
    p('The county pro forma (chapter 03) estimates how often a duplex site can cover land, construction, fees and a normal builder return. We scale each county’s rate against Philadelphia, cap the central case at Philadelphia’s observed rate, and let strong markets reach twice that rate in the high case; the first two years count at half effect.'),
    el('h3', {class: 'wt-question'}, 'How many single-family homes are eligible outside Philadelphia?'),
    p('Pennsylvania has no statewide parcel-level zoning inventory, so we cannot measure the share directly. The central and high cases assume all single-family homes outside Philadelphia are on lots limited to one home, a simplifying upper-bound proxy rather than a known fact; the low case uses 85% statewide, matching Philadelphia’s measured share, while Philadelphia uses 85% in every case. Parcel-level zoning records would replace this assumption and narrow one of the model’s important uncertainties.'),
    sfOnlyCheck(evidence.sfOnlyCheck),
    table('Statewide missing-middle additions, 2027–2031', ['Case', 'Attached rate', 'Detached rate', 'Market cap', 'Eligible outside Philadelphia', 'Five years'],
      [row('Low', range.low, totals[0]), row('Central', values, totals[1]), row('High', range.high, totals[2])],
      {numeric: true, footnote: '*The 100% share is assumed, not measured. Rates are per 1,000 homes a year. Philadelphia uses 85% eligibility in all three cases; the low attached rate comes from the 2010–2018 Philadelphia comparison.'}),
    sources('Sources: ', ['Philadelphia permits and property assessments', ['Portland Residential Infill Project', 'https://www.portland.gov/bps/planning/rip/news/2023/7/5/new-study-shows-promising-housing-production-results-residential'], ['Minneapolis 2040 indicators', 'https://www.minneapolisfed.org/article/2026/minneapolis-2040-plan-indicators-point-to-stable-rents-stalled-development']]));
}

function fees(root, records, values, ranges, feeCases, benchmark) {
  const fee = values.pa_fee_per_unit, cut = values.development_fee_reduction;
  const {prose, figures, detail} = chapter(root, {index: '06', kicker: 'DEVELOPMENT FEES', title: 'How much more gets built if fees are halved?', accent: 'fees',
    paragraphs: [`The competition sets development fees at $50,000 per home. Pennsylvania’s published fees are far lower: adding them up item by item for a new 1,800 sq ft home gives about ${usd(feeCases.low.total_rounded)} in Philadelphia, ${usd(feeCases.central.total_rounded)} in a typical township or borough and ${usd(feeCases.high.total_rounded)} where a township also charges a transportation impact fee. The dashboard halves that Pennsylvania fee; the $50,000 benchmark is kept below as the competition case.`,
      'We compare the saving with each county’s cost per new home and apply a published supply elasticity: the percent more homes built for each percent lower cost. The first slider lets you test other fee levels, including the benchmark.']});
  explorer(prose, figures, records, values, 'fees', feesAdditional, [
    ['pa_fee_per_unit', 'Fee per home today', 0, 80000, 100, usd],
    ['development_fee_reduction', 'Share of the fee removed', 0, 1, 0.05, percent],
    ['fee_supply_elasticity', 'Supply elasticity', 0.1, 2.6, 0.1, v => v.toFixed(1)]
  ], 'Change the fee and response');
  const costs = records.map(r => r.feeCostPerUnit).sort((a, b) => a - b);
  const median = costs[Math.floor(costs.length / 2)];
  const philadelphia = records.find(r => r.name === 'Philadelphia').feeCostPerUnit;
  const totals = ['Low', '', 'High'].map(b => records.reduce((sum, r) => sum + r[`fees${b}`], 0));
  const itemTable = (key) => {
    const c = feeCases[key];
    return table(`${c.label}: ${usd(c.total)} per new home`, ['Item', 'Amount', 'Basis'],
      c.items.map(i => [link(i.item, i.source), usd(i.usd), i.basis]));
  };
  detail.append(
    p('Pennsylvania limits what municipalities may charge. Transportation impact fees are allowed only under Article V-A of the Municipalities Planning Code (Act 209 of 1990) and few townships levy them; water and sewer tapping fees (Act 57 of 2003) are set by each authority from its system costs. Everything else is permit and inspection fees. We itemized three cases from published schedules:'),
    itemTable('low'), itemTable('central'), itemTable('high'),
    p('Philadelphia’s building-trade permits stand in for permit fees elsewhere, which vary by municipality. Philadelphia charges no tapping fee, so it is the low case. Tapping fees come from a 2010 survey of Berks County systems, inflated to 2024 dollars; water tapping fees are not included, so the central and high cases understate where a separate water authority charges one.'),
    p('For each county, we estimate the cost of a single-family home, duplex, fourplex and sixplex from construction, soft costs, land, fees and a normal builder return, then weight those prototypes by the county’s 2022–2025 permit mix. The median modeled cost is about ', strong(`${usd(Math.round(median / 1000) * 1000)} per home`), `, ranging from roughly ${usd(Math.round(philadelphia / 1000) * 1000)} in Philadelphia, where most permits are apartments, to ${usd(Math.round(costs.at(-1) / 1000) * 1000)} in the highest-cost county. Halving the central Pennsylvania fee saves ${usd(fee * cut)}, about 1% of that cost; the benchmark saving of $25,000 is 5–10%.`),
    equation('Fee-cut additions', 'baseline permits × supply elasticity', `× (${usd(fee * cut)} ÷ county cost per new home) × 0.82 net homes per permit`),
    p('Published U.S. estimates for metro areas over 2000–2010 put the central supply elasticity at ', strong(String(values.fee_supply_elasticity)), ', meaning a 1% reduction in building cost corresponds to a 0.5% supply response; the low and high cases use ', strong(String(ranges.feesRange.low.fee_supply_elasticity)), ' and ', strong(String(ranges.feesRange.high.fee_supply_elasticity)), ' together with the low and high fee. Because the underlying studies measure decade-long responses rather than a five-year Pennsylvania effect, the lower value may be more plausible over our shorter horizon. We assume all of the fee saving lowers building costs rather than undeveloped-land values, consistent with studies finding that impact fees appear in new-home and developed-lot prices.'),
    table('Pennsylvania fees and the competition benchmark, net homes over five years', ['Case', 'Fee per home', '50% cut', 'Low', 'Central', 'High'], [
      ['Pennsylvania fees (dashboard)', `${usd(feeCases.low.total_rounded)}–${usd(feeCases.high.total_rounded)}`, `${usd(feeCases.low.total_rounded * cut)}–${usd(feeCases.high.total_rounded * cut)}`, num(totals[0]), num(totals[1]), num(totals[2])],
      ['Competition benchmark', usd(benchmark.feePerUnit), usd(benchmark.feePerUnit * cut), num(benchmark.low), num(benchmark.central), num(benchmark.high)]
    ], {numeric: true, footnote: 'The Pennsylvania low and high also use the low and high fee; the benchmark row varies only the elasticity. The feasibility calculation that sets each county’s cost per home and the other scenarios’ market factors keeps the $50,000 benchmark fee.'}),
    sources('Sources: ', [['Baum-Snow and Duranton, 2025', 'https://www.nber.org/papers/w33694'], el('span', {}, 'Ihlanfeldt and Shaughnessy (2004) and Evans-Cowley et al. (2005), summarized in ', link('Bryant et al. (2012)', 'https://eprints.qut.edu.au/55929/')), el('span', {}, 'fee benchmark from the ', link('competition handbook', 'https://housingchallenge.turnout.rocks/handbook.html')), 'fee items as linked in the tables']));
}

function sensitivity(root, uncertainty) {
  const {prose, figures, detail} = chapter(root, {index: '07', kicker: 'UNCERTAINTY', title: 'Ranges show sensitivity, not probability', accent: 'baseline',
    paragraphs: ['The dashboard’s Low, Central and High cases expose each scenario’s selected evidence bounds while holding the baseline at its central value. They show how weaker or stronger responses change the result; they do not cover every uncertain cost and feasibility input or measure uncertainty in the public data.',
      'Each bar is the change in the statewide total when one input moves from its low to its high value and everything else stays central. Longer bars are where better evidence would help most.']});
  const labels = {adu: 'ADUs', middle: 'Missing middle', fees: 'Fee cut'};
  const picker = select('Scenario', Object.entries(labels), 'middle');
  const out = readout('');
  const title = el('span');
  const holder = card(figures, 'ONE INPUT AT A TIME · LOW TO HIGH', title);
  const draw = () => {
    const key = picker.node.value;
    title.textContent = `${labels[key]}: inputs that move the total most`;
    const rows = uncertainty.ranking[key].slice(0, 6);
    bars(holder, rows.map(r => ({label: r.label, value: r.swing, color: COLORS[key], note: `${compact(r.atLow)} → ${compact(r.atHigh)}`})),
      {stacked: true, label: `Inputs that move the ${labels[key]} total most`});
    const joint = uncertainty.joint[key];
    out.value.textContent = `${compact(joint.p10)}–${compact(joint.p90)}`;
    out.label.textContent = `8 in 10 draws when all ${labels[key].toLowerCase()} inputs vary together`;
  };
  picker.node.addEventListener('change', draw);
  const j = uncertainty.joint;
  prose.append(picker.field, out.node);
  detail.append(
    p(`We also vary every assumption with a documented range together, including uptake, eligibility, construction costs, land share, returns and site values. Each of ${num(uncertainty.draws)} simulations draws those inputs independently from triangular distributions between their low and high values, with the central estimate as the peak and a fixed random seed.`),
    table('Combined sensitivity: statewide five-year additions', ['Scenario', '10th percentile', 'Median', '90th percentile'],
      Object.entries(labels).map(([key, label]) => [label, round(j[key].p10, 100), round(j[key].p50, 100), round(j[key].p90, 100)]),
      {numeric: true, footnote: 'The percentiles describe the assumptions we tested, not the probability of any outcome. Inputs are drawn independently, so the bands do not capture real-world relationships such as construction costs and required returns moving together.'}),
    el('p', {class: 'method-source'}, 'The baseline’s historical error range is calculated separately and is not combined with the policy sensitivity runs. County additions are rounded to whole units before statewide totals are summed, and each reform is modeled independently.'));
  draw();
}

const COUNTY_TYPES = [['Philadelphia', 'Philadelphia'], ['Allegheny', 'Allegheny'], ['Philly suburbs', 'Philadelphia suburbs'], ['Other urban', 'Other urban'], ['Rural', 'Rural']];

function geography(root, byCountyType) {
  const {prose, figures, detail} = chapter(root, {index: '08', kicker: 'GEOGRAPHY', title: 'State totals conceal local differences', accent: 'baseline',
    paragraphs: ['The table sums each county’s central five-year estimate into groups, with rural counties defined as having fewer than 291 people per square mile.',
      'Each reform lands in different places: fee savings follow where building already happens, while ADUs and missing middle follow the existing single-family stock and where building pays.']});
  const types = byCountyType.types;
  const keys = [['adu', 'ADUs'], ['middle', 'Missing middle'], ['fees', 'Fee cut']];
  const holder = card(figures, 'CENTRAL ESTIMATES · FIVE YEARS', 'Where each reform’s homes would be permitted',
    legend(COUNTY_TYPES.map(([, label], i) => [['#102c43', '#39596f', '#7996a9', '#a9bccb', '#d3dde4'][i], label])));
  const shades = ['#102c43', '#39596f', '#7996a9', '#a9bccb', '#d3dde4'];
  const root_ = canvas(holder, keys.length * 44 + 10, 'Share of each reform’s statewide additions by county type');
  const left = 104, width = W - left;
  keys.forEach(([key, label], i) => {
    const y = i * 44 + 8;
    const sum = COUNTY_TYPES.reduce((s, [name]) => s + types[name][key], 0);
    text(root_, left - 12, y + 14, label, {'text-anchor': 'end', class: 'wt-label'});
    let x = left;
    COUNTY_TYPES.forEach(([name, display], k) => {
      const w = types[name][key] / sum * width;
      tip(svg('rect', {x, y: y + 4, width: Math.max(w - 1.5, 1), height: 14, fill: shades[k]}, root_), `${display}: ${num(types[name][key])} (${Math.round(types[name][key] / sum * 100)}%)`);
      if (w > 34) text(root_, x + 5, y + 32, `${Math.round(types[name][key] / sum * 100)}%`, {class: 'wt-axis'});
      x += w;
    });
  });
  detail.append(table('Central estimates by county type, 2027–2031', ['County type', 'Counties', 'Baseline', 'ADUs', 'Missing middle', 'Fee cut'],
    COUNTY_TYPES.map(([name, label]) => {
      const t = types[name];
      return [label, num(t.counties), num(t.baseline), num(t.adu), num(t.middle), num(t.fees)];
    }), {numeric: true, className: 'county-type-table'}));
}

function reproducibility(root) {
  chapter(root, {index: '09', kicker: 'REPRODUCIBILITY', title: 'Reproduce Pennsylvania before extending the model', solo: true,
    paragraphs: ['Replicability and scalability account for 25% of the challenge score, so we begin with a Pennsylvania build that another person can reproduce from a clean checkout using pinned dependencies, documented fetch and build steps, archived source files with checksums, and tests that compare assumptions with calibration outputs. The README walks through the locked environment, data fetch, dashboard rebuild and model tests.',
      'Running the model in another state would strengthen the case for portability, but it cannot substitute for a reproducible Pennsylvania build. A credible extension would need that state’s own permit series, housing-stock denominator, zoning eligibility, fee structure and locally calibrated response rates; the Pennsylvania assumptions should not be carried over unchanged.',
      el('p', {class: 'method-source'}, 'The ', el('button', {class: 'inline-nav', type: 'button', 'data-go': 'sources'}, 'Data sources page'), ' lists public records and references, while the project repository holds the assumptions ledger, calibration files, build commands and tests.')]});
}

function elsewhere(root, ledger, feasibilityLedger) {
  const {prose} = chapter(root, {index: '10', kicker: 'USING THIS ELSEWHERE', title: 'What to change for another state', solo: true,
    paragraphs: ['The formulas do not depend on Pennsylvania; the inputs do. Every input in the assumptions ledger says how to set it for another state, and most need only data every state already has. In order:']});
  const steps = [
    ['Baseline', 'Swap in the state’s county series from the Census Building Permits Survey, which covers every county in the country, and rerun the back-test to get its error band.'],
    ['Net homes per permit', 'Compare the state’s decennial housing unit counts with its permits for each decade.'],
    ['Housing stock', 'Use ACS units-in-structure (table B25024) for detached and attached single family homes, as here.'],
    ['ADU eligibility', 'Measure the share of single family lots with room for a detached unit: parcel area minus building footprint. County parcel files and national building footprints make this possible almost anywhere; suburban lots are far larger than urban ones, so measure several county types.'],
    ['ADU uptake', 'Pick comparison places with similar climate, rents and rules (parking, owner occupancy, size limits).'],
    ['Missing middle eligibility', 'Find the share of single family lots in single-family-only zones from a zoning atlas or a sample of municipal codes, and check it against ACS units-in-structure totals.'],
    ['Missing middle rate', 'Where one city has parcel-level permits and zoning, compare conversions in districts that do and do not allow 2+ homes, as we did in Philadelphia. Otherwise keep the Philadelphia rate for rowhouses and the Portland and Minneapolis rate for detached lots.'],
    ['Fees', 'Add up published permit, plan review, impact and water and sewer connection fees for a typical new home in a high-fee city and a typical municipality.'],
    ['Costs and values', 'Use the regional Census construction price and the state’s own assessor data for the new-home premium.']
  ];
  prose.append(el('ol', {class: 'method-steps'}, ...steps.map(([title, text]) => el('li', {}, strong(title), ' ', text))));
  const changes = Object.entries({...ledger, ...feasibilityLedger})
    .filter(([, entry]) => entry.adapt && entry.adapt !== 'Keep.')
    .map(([, entry]) => [entry.label, entry.adapt]);
  prose.append(table('Inputs that change for another state', ['Input', 'How to set it'], changes),
    p('Inputs not listed (ramp-up, pass-through, building cost shares, profit) come from national evidence or are team choices that do not depend on Pennsylvania.'));
}

function limits(root) {
  chapter(root, {index: '', kicker: 'READ THE RESULTS', title: 'What these estimates can and cannot say', solo: true,
    paragraphs: ['These calculations show potential net additions to the housing stock under stated assumptions, rather than completed homes or causal policy effects. They do not estimate affordability, demand response, displacement, financing or parcel-level legal capacity, while the statewide housing-need projection appears only as context and does not enter any formula.',
      'Because each reform is tested separately against the same baseline, their totals are alternatives and should not be stacked. The results are most useful for seeing which mechanisms drive the estimates and where better local data could narrow the uncertainty.']});
}

export function renderWalkthrough(root, data) {
  const {records, statewidePermitHistory, meta} = data;
  const {values, feasibilityLedger} = meta.assumptions;
  const evidence = meta.walkthrough;
  root.replaceChildren();
  // Unrounded model inputs, so the sliders reproduce the published low, central and high.
  const exact = records.map(r => ({...r, ...evidence.scenarioInputs[r.id]}));
  const ranges = meta.assumptions;
  revisions(root, records);
  baseline(root, statewidePermitHistory, evidence.backtest, records, meta);
  whatCounts(root);
  feasibility(root, records, evidence.countyInputs, evidence.buildingTypes, feasibilityLedger, values);
  adu(root, exact, values, ranges, evidence.aduLots);
  middle(root, exact, values, evidence.philadelphia, evidence.benchmarks, ranges, evidence);
  fees(root, exact, values, ranges, evidence.feeCases, meta.feeBenchmark);
  sensitivity(root, meta.uncertainty);
  geography(root, meta.byCountyType);
  reproducibility(root);
  elsewhere(root, ranges.ledger, feasibilityLedger);
  limits(root);
}
