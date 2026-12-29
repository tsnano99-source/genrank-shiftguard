/* GenRank ShiftGuard static report — progressive enhancement.
   Every table is already rendered in index.html; this script only switches
   scopes/variants, filters the brand tables and renders the method detail
   panel from data.json (which is generated from the same real report JSON). */
(function () {
  'use strict';

  var state = {
    scope: 'pooled',
    variant: 'combined_default',
    cat: 'services-health-dental',
    filter: 'ALL',
    query: ''
  };
  var DATA = null;

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pct(x) { return x == null ? '—' : (x * 100).toFixed(1) + '%'; }

  function scopeNode(scope) {
    return scope === 'pooled' ? DATA.pooled : DATA.categories[scope];
  }
  function scopeName(scope) {
    if (scope === 'pooled') { return '통합(Pooled, 2개 카테고리)'; }
    return DATA.categories[scope].name + ' (' + scope + ')';
  }
  function variantLabel(key) {
    for (var i = 0; i < DATA.meta.variants.length; i++) {
      if (DATA.meta.variants[i].key === key) { return DATA.meta.variants[i].label; }
    }
    return key;
  }

  /* ---------- Section 2: method comparison ---------- */
  function renderVariantTable() {
    var node = scopeNode(state.scope);
    var tbody = document.getElementById('variant-tbody');
    if (!tbody || !node) { return; }
    var rows = DATA.meta.variants.map(function (v) {
      var d = node.variant_display[v.key];
      var sel = v.key === state.variant ? ' is-selected' : '';
      return '<tr data-variant="' + esc(v.key) + '" class="variant-row' + sel + '" tabindex="0">' +
        '<th scope="row">' + esc(v.label) + '</th>' +
        '<td class="num">' + esc(d.signals) + '</td>' +
        '<td class="num">' + esc(d.labeled_signals) + '</td>' +
        '<td class="num">' + esc(d.reversed) + '</td>' +
        '<td class="num">' + esc(d.false_alarm_rate) + '</td>' +
        '<td class="num">' + esc(d.precision) + '</td>' +
        '<td class="num">' + esc(d.recall) + '</td>' +
        '<td class="num">' + esc(d.fa_reduction_relative) + '</td>' +
        '<td class="num">' + esc(d.fa_reduction_count) + '</td>' +
        '<td class="num">' + esc(d.alarm_reduction) + '</td>' +
        '</tr>';
    });
    tbody.innerHTML = rows.join('');
    var title = document.getElementById('variant-table-title');
    if (title) { title.textContent = '표 4. 탐지 방법 5종 — ' + scopeName(state.scope); }
    renderVariantDetail();
  }

  function renderVariantDetail() {
    var node = scopeNode(state.scope);
    var panel = document.getElementById('variant-detail');
    if (!panel || !node) { return; }
    var d = node.variant_display[state.variant];
    var conf = d.confusion || {};
    var bar;
    if (d.fa_rate == null) {
      bar = '<p class="muted">라벨 보유 SIGNAL이 없어 오경보율을 계산하지 않습니다 (—).</p>';
    } else {
      var left = Math.max(0, Math.min(100, d.fa_lo * 100));
      var right = Math.max(0, Math.min(100, d.fa_hi * 100));
      var dot = Math.max(0, Math.min(100, d.fa_rate * 100));
      bar = '<div class="ci-chart" role="img" aria-label="오경보율 ' + pct(d.fa_rate) +
        ', 95% CI ' + pct(d.fa_lo) + '–' + pct(d.fa_hi) + '">' +
        '<div class="ci-track">' +
        '<div class="ci-range" style="left:' + left.toFixed(1) + '%;width:' + Math.max(right - left, 0.6).toFixed(1) + '%"></div>' +
        '<div class="ci-dot" style="left:' + dot.toFixed(1) + '%"></div>' +
        '</div>' +
        '<div class="ci-axis"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>' +
        '</div>';
    }
    function row(label, value) {
      return '<div><dt>' + esc(label) + '</dt><dd class="num">' + esc(value) + '</dd></div>';
    }
    panel.innerHTML =
      '<h3>선택한 방법 상세 — ' + esc(scopeName(state.scope)) + ' · ' + esc(variantLabel(state.variant)) + '</h3>' +
      '<dl class="detail-grid">' +
      row('경보(SIGNAL)', d.signals + ' / ' + d.alarms_total) +
      row('표본 부족', d.insufficient_sample) +
      row('라벨 보유 SIGNAL', d.labeled_signals) +
      row('오경보율 (되돌림)', d.false_alarm_rate) +
      row('정밀도', d.precision) +
      row('재현율', d.recall) +
      row('혼동행렬 TP / FP / FN / TN', (conf.tp == null ? '—' : conf.tp) + ' / ' +
        (conf.fp == null ? '—' : conf.fp) + ' / ' + (conf.fn == null ? '—' : conf.fn) + ' / ' +
        (conf.tn == null ? '—' : conf.tn)) +
      row('오경보 감소율 (비율 기준)', d.fa_reduction_relative) +
      '</dl>' +
      '<p class="rule"><strong>규칙:</strong> ' + esc(DATA.meta.rules[state.variant] || '') + '</p>' +
      '<h4>오경보율과 95% Wilson 신뢰구간 (' + esc(d.fa_count_total) + ')</h4>' + bar;
  }

  function wireVariantControls() {
    $all('[data-scope]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.scope = btn.getAttribute('data-scope');
        $all('[data-scope]').forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        renderVariantTable();
      });
    });
    var tbody = document.getElementById('variant-tbody');
    if (tbody) {
      tbody.addEventListener('click', function (ev) {
        var tr = ev.target.closest ? ev.target.closest('tr[data-variant]') : null;
        if (!tr) { return; }
        state.variant = tr.getAttribute('data-variant');
        renderVariantTable();
      });
      tbody.addEventListener('keydown', function (ev) {
        if (ev.key !== 'Enter' && ev.key !== ' ') { return; }
        var tr = ev.target.closest ? ev.target.closest('tr[data-variant]') : null;
        if (!tr) { return; }
        ev.preventDefault();
        state.variant = tr.getAttribute('data-variant');
        renderVariantTable();
      });
    }
  }

  /* ---------- Section 3: latest brand tables ---------- */
  function setActivePanel() {
    $all('[data-cat-panel]').forEach(function (panel) {
      panel.hidden = panel.getAttribute('data-cat-panel') !== state.cat;
    });
    $all('[data-cat-btn]').forEach(function (btn) {
      var on = btn.getAttribute('data-cat-btn') === state.cat;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
    });
  }

  function applyFilter() {
    var panel = $('[data-cat-panel="' + state.cat + '"]');
    if (!panel) { return; }
    var rows = $all('tbody tr', panel).filter(function (r) { return !r.classList.contains('empty-row'); });
    var emptyRow = $('tbody tr.empty-row', panel);
    var q = state.query.trim().toLowerCase();
    var shown = 0;
    rows.forEach(function (r) {
      var labelOk = state.filter === 'ALL' || r.getAttribute('data-label') === state.filter;
      var queryOk = q === '' || (r.getAttribute('data-search') || '').indexOf(q) !== -1;
      var show = labelOk && queryOk;
      r.hidden = !show;
      if (show) { shown += 1; }
    });
    if (emptyRow) { emptyRow.hidden = shown !== 0; }
    var count = document.getElementById('brand-count');
    if (count) {
      var catName = DATA.categories[state.cat] ? DATA.categories[state.cat].name : state.cat;
      var filterName = state.filter === 'ALL' ? '' : ' · ' + (DATA.meta.label_text[state.filter] || state.filter) + ' 필터';
      count.textContent = catName + ' — 상위 ' + rows.length + '개 중 ' + shown + '개 표시' + filterName +
        (q !== '' ? ' · 검색어 "' + state.query.trim() + '"' : '');
    }
  }

  function wireBrandControls() {
    $all('[data-cat-btn]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.cat = btn.getAttribute('data-cat-btn');
        setActivePanel();
        applyFilter();
      });
    });
    $all('[data-label-filter]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.filter = btn.getAttribute('data-label-filter');
        $all('[data-label-filter]').forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        applyFilter();
      });
    });
    var search = document.getElementById('brand-search');
    if (search) {
      search.addEventListener('input', function () {
        state.query = search.value || '';
        applyFilter();
      });
    }
    setActivePanel();
    applyFilter();
  }

  function init() {
    if (typeof fetch !== 'function') { return; }
    fetch('./data.json')
      .then(function (res) { return res.ok ? res.json() : Promise.reject(new Error('HTTP ' + res.status)); })
      .then(function (data) {
        DATA = data;
        wireVariantControls();
        wireBrandControls();
      })
      .catch(function () {
        /* Opened from file:// or data.json unavailable: static HTML tables remain. */
        $all('[data-cat-panel]').forEach(function (panel, i) { panel.hidden = i !== 0; });
        $all('[data-cat-btn], [data-label-filter]').forEach(function (btn) { btn.disabled = true; });
      });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
