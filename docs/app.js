/* GenRank ShiftGuard static report — progressive enhancement with graceful fallback.
   Every table is already rendered in index.html, so the page stays readable even
   if this script or data.json fails to load. The script only:
     - filters/switches the brand tables (works without data.json)
     - switches method-comparison scopes/variants and renders the detail panel
       from data.json (the pre-rendered pooled/default table remains as fallback)
   All DOM access and rendering is guarded; a failure shows a notice and keeps
   the static content instead of breaking the page. */
(function () {
  'use strict';

  var DATA = null;
  var loading = false;
  var variantWired = false;
  var brandWired = false;
  var FETCH_TIMEOUT_MS = 8000;

  var FILTER_LABEL = {
    ALL: '전체',
    SIGNAL: 'SIGNAL',
    NOISE: 'NOISE',
    INSUFFICIENT_SAMPLE: '표본 부족'
  };

  var state = {
    scope: 'pooled',
    variant: 'combined_default',
    cat: '',
    filter: 'ALL',
    query: ''
  };

  function $(sel, root) {
    try { return (root || document).querySelector(sel); } catch (e) { return null; }
  }
  function $all(sel, root) {
    try { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); } catch (e) { return []; }
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pct(x) { return x == null ? '—' : (x * 100).toFixed(1) + '%'; }
  function num(v) { return (typeof v === 'number' && isFinite(v)) ? v : null; }

  function safe(fn) {
    return function () {
      try {
        return fn.apply(this, arguments);
      } catch (e) {
        setStatus('error', '화면을 갱신하는 중 오류가 발생했습니다. 미리 렌더링된 정적 표는 그대로 볼 수 있습니다.');
        return undefined;
      }
    };
  }

  function setStatus(kind, message) {
    var el = document.getElementById('app-status');
    if (!el) { return; }
    if (!message) {
      el.hidden = true;
      el.textContent = '';
      el.className = 'app-status';
      return;
    }
    el.hidden = false;
    el.className = 'app-status' + (kind === 'error' ? ' is-error' : '');
    el.textContent = message;
    if (kind === 'error') {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = '다시 불러오기';
      btn.addEventListener('click', function () { loadData(true); });
      el.appendChild(btn);
    }
  }

  /* ---------- data access ---------- */
  function hasVariantData() {
    return !!(DATA && DATA.meta && DATA.meta.variants && DATA.pooled &&
      DATA.pooled.variant_display && DATA.categories);
  }

  function scopeNode(scope) {
    if (!DATA) { return null; }
    if (scope === 'pooled') { return DATA.pooled || null; }
    return (DATA.categories && DATA.categories[scope]) || null;
  }

  function scopeName(scope) {
    if (!DATA) { return scope; }
    if (scope === 'pooled') { return '통합(Pooled, 2개 카테고리)'; }
    var cat = DATA.categories && DATA.categories[scope];
    return (cat && cat.name ? cat.name : scope) + ' (' + scope + ')';
  }

  function variantLabel(key) {
    if (!DATA || !DATA.meta || !DATA.meta.variants) { return key; }
    for (var i = 0; i < DATA.meta.variants.length; i++) {
      if (DATA.meta.variants[i].key === key) { return DATA.meta.variants[i].label; }
    }
    return key;
  }

  function variantDisplay(node, key) {
    if (!node || !node.variant_display) { return null; }
    return node.variant_display[key] || null;
  }

  /* ---------- Section 2: method comparison ---------- */
  function renderVariantTable() {
    if (!hasVariantData()) { return; }
    var node = scopeNode(state.scope);
    var tbody = document.getElementById('variant-tbody');
    if (!tbody || !node) { return; }

    var variants = DATA.meta.variants || [];
    // Keep the selected variant valid for this scope; fall back to the first one.
    var selected = null;
    for (var s = 0; s < variants.length; s++) {
      if (variants[s].key === state.variant && variantDisplay(node, variants[s].key)) {
        selected = state.variant;
        break;
      }
    }
    if (selected === null && variants.length) {
      for (var f = 0; f < variants.length; f++) {
        if (variantDisplay(node, variants[f].key)) { selected = variants[f].key; break; }
      }
    }
    if (selected === null) { return; }
    state.variant = selected;

    var rows = [];
    variants.forEach(function (v) {
      var d = variantDisplay(node, v.key);
      if (!d) { return; }
      var sel = v.key === state.variant ? ' is-selected' : '';
      rows.push('<tr data-variant="' + esc(v.key) + '" class="variant-row' + sel + '" tabindex="0">' +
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
        '</tr>');
    });
    if (!rows.length) { return; }
    tbody.innerHTML = rows.join('');
    var title = document.getElementById('variant-table-title');
    if (title) { title.textContent = '표 4. 탐지 방법 5종 — ' + scopeName(state.scope); }
    renderVariantDetail();
  }

  function renderVariantDetail() {
    if (!hasVariantData()) { return; }
    var node = scopeNode(state.scope);
    var panel = document.getElementById('variant-detail');
    if (!panel || !node) { return; }
    var d = variantDisplay(node, state.variant);
    if (!d) { return; }
    var conf = d.confusion || {};
    var bar;
    if (num(d.fa_rate) == null) {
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
      '<p class="rule"><strong>규칙:</strong> ' + esc((DATA.meta.rules || {})[state.variant] || '') + '</p>' +
      '<h4>오경보율과 95% Wilson 신뢰구간 (' + esc(d.fa_count_total) + ')</h4>' + bar;
  }

  function setVariantControlsEnabled(on) {
    $all('[data-scope]').forEach(function (b) { b.disabled = !on; });
    $all('#variant-tbody tr[data-variant]').forEach(function (tr) {
      tr.setAttribute('tabindex', on ? '0' : '-1');
      if (on) {
        tr.removeAttribute('aria-disabled');
        tr.classList.remove('is-disabled');
      } else {
        tr.setAttribute('aria-disabled', 'true');
        tr.classList.add('is-disabled');
      }
    });
  }

  function wireVariantControls() {
    if (variantWired) { return; }
    variantWired = true;

    $all('[data-scope]').forEach(function (btn) {
      btn.addEventListener('click', safe(function () {
        state.scope = btn.getAttribute('data-scope') || 'pooled';
        $all('[data-scope]').forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        renderVariantTable();
      }));
    });

    var tbody = document.getElementById('variant-tbody');
    if (tbody) {
      tbody.addEventListener('click', safe(function (ev) {
        var tr = (ev.target && ev.target.closest) ? ev.target.closest('tr[data-variant]') : null;
        if (!tr || !hasVariantData()) { return; }
        state.variant = tr.getAttribute('data-variant');
        renderVariantTable();
      }));
      tbody.addEventListener('keydown', safe(function (ev) {
        if (ev.key !== 'Enter' && ev.key !== ' ') { return; }
        var tr = (ev.target && ev.target.closest) ? ev.target.closest('tr[data-variant]') : null;
        if (!tr || !hasVariantData()) { return; }
        ev.preventDefault();
        state.variant = tr.getAttribute('data-variant');
        renderVariantTable();
      }));
    }
  }

  /* ---------- Section 3: latest brand tables (no data.json needed) ---------- */
  function currentPanel() {
    var panels = $all('[data-cat-panel]');
    for (var i = 0; i < panels.length; i++) {
      if (panels[i].getAttribute('data-cat-panel') === state.cat) { return panels[i]; }
    }
    return panels.length ? panels[0] : null;
  }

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
    var panel = currentPanel();
    if (!panel) { return; }
    var rows = $all('tbody tr', panel).filter(function (r) { return !r.classList.contains('empty-row'); });
    var emptyRow = $('tbody tr.empty-row', panel);
    var q = state.query.trim().toLowerCase();
    var shown = 0;
    rows.forEach(function (r) {
      var label = r.getAttribute('data-label') || '';
      var search = r.getAttribute('data-search') || '';
      var labelOk = state.filter === 'ALL' || label === state.filter;
      var queryOk = q === '' || search.indexOf(q) !== -1;
      var show = labelOk && queryOk;
      r.hidden = !show;
      if (show) { shown += 1; }
    });
    if (emptyRow) { emptyRow.hidden = shown !== 0; }
    var count = document.getElementById('brand-count');
    if (count) {
      var catName = panel.getAttribute('data-cat-name') || state.cat;
      var filterName = state.filter === 'ALL' ? '' : ' · ' + (FILTER_LABEL[state.filter] || state.filter) + ' 필터';
      count.textContent = catName + ' — 상위 ' + rows.length + '개 중 ' + shown + '개 표시' + filterName +
        (q !== '' ? ' · 검색어 "' + state.query.trim() + '"' : '');
    }
  }

  function wireBrandControls() {
    if (brandWired) { return; }
    brandWired = true;
    var panels = $all('[data-cat-panel]');
    if (!panels.length) { return; }
    state.cat = panels[0].getAttribute('data-cat-panel') || '';

    $all('[data-cat-btn]').forEach(function (btn) {
      btn.addEventListener('click', safe(function () {
        state.cat = btn.getAttribute('data-cat-btn') || state.cat;
        setActivePanel();
        applyFilter();
      }));
    });
    $all('[data-label-filter]').forEach(function (btn) {
      btn.addEventListener('click', safe(function () {
        state.filter = btn.getAttribute('data-label-filter') || 'ALL';
        $all('[data-label-filter]').forEach(function (b) {
          var on = b === btn;
          b.classList.toggle('is-active', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        applyFilter();
      }));
    });
    var search = document.getElementById('brand-search');
    if (search) {
      search.addEventListener('input', safe(function () {
        state.query = search.value || '';
        applyFilter();
      }));
    }
    setActivePanel();
    applyFilter();
  }

  /* ---------- Weekly memo copy button (works without data.json) ---------- */
  function legacyCopy(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (e) {
      return false;
    }
  }

  function wireCopyButtons() {
    $all('[data-copy-target]').forEach(function (btn) {
      btn.addEventListener('click', safe(function () {
        var target = document.getElementById(btn.getAttribute('data-copy-target'));
        if (!target) { return; }
        var text = target.textContent || '';
        var status = document.getElementById('copy-status');
        function done(ok) {
          if (status) {
            status.textContent = ok
              ? '복사했습니다. 팀 메신저에 붙여 넣으세요.'
              : '복사하지 못했습니다. 메모 텍스트를 직접 선택해 복사해 주세요.';
          }
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(legacyCopy(text)); });
        } else {
          done(legacyCopy(text));
        }
      }));
    });
  }

  /* ---------- data.json loading with timeout, validation and retry ---------- */
  function degrade() {
    DATA = null;
    setVariantControlsEnabled(false);
    var msg = '대화형 데이터(data.json)를 불러오지 못해, 미리 렌더링된 정적 표를 그대로 표시합니다. ' +
      '브랜드 표의 카테고리 전환·검색·판정 필터는 계속 동작합니다.';
    if (window.location && window.location.protocol === 'file:') {
      msg = '이 페이지를 로컬 파일(file://)로 열어 data.json을 불러오지 못했습니다. 미리 렌더링된 정적 표를 표시합니다.';
    }
    setStatus('error', msg);
  }

  function loadData(manual) {
    if (loading) { return; }
    if (typeof fetch !== 'function') { degrade(); return; }
    loading = true;
    if (manual) { setStatus('info', '대화형 데이터를 다시 불러오는 중입니다…'); }

    var timer = null;
    var controller = (typeof AbortController === 'function') ? new AbortController() : null;
    if (controller) {
      timer = setTimeout(function () { try { controller.abort(); } catch (e) { /* ignore */ } }, FETCH_TIMEOUT_MS);
    }
    var opts = { cache: 'no-cache' };
    if (controller) { opts.signal = controller.signal; }

    fetch('./data.json', opts)
      .then(function (res) {
        if (!res || !res.ok) { throw new Error('HTTP ' + (res ? res.status : '?')); }
        return res.json();
      })
      .then(function (data) {
        if (timer) { clearTimeout(timer); }
        if (!data || !data.meta || !data.pooled || !data.categories) {
          throw new Error('unexpected data shape');
        }
        DATA = data;
        loading = false;
        wireVariantControls();
        setVariantControlsEnabled(true);
        try {
          renderVariantTable();
          setStatus('info', '');
        } catch (e) {
          setStatus('error', '대화형 표를 그리는 중 오류가 발생했습니다. 미리 렌더링된 정적 표를 표시합니다.');
        }
      })
      .catch(function () {
        if (timer) { clearTimeout(timer); }
        loading = false;
        degrade();
      });
  }

  function init() {
    try { wireBrandControls(); } catch (e) { /* static tables remain */ }
    try { wireCopyButtons(); } catch (e) { /* copy button stays inert */ }
    try { setVariantControlsEnabled(false); } catch (e) { /* ignore */ }
    loadData(false);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
