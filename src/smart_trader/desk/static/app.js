(() => {
  'use strict';

  const TF_SECONDS = { H1: 3600, H4: 14400, D1: 86400 };
  const ACCOUNT_REFRESH_MS = 3000;
  const CHART_REFRESH_MS = 30000;
  const QUOTES_RETRY_MS = 2000;

  const state = {
    instruments: [],
    watchlist: [],
    conditions: {},
    quotes: {},
    feed: { connected: false, last_error: null, reconnects: 0 },
    selected: null,
    timeframe: 'H1',
    account: null,
    accountError: null,
    candleError: null,
    toolboxTab: 'positions',
    chart: null,
    candleSeries: null,
    lastBars: [],
    trading: {
      enabled: false,
      positions: [],
      orders: [],
      account_state: null,
      feed: {},
      operations: [],
      version: 0,
    },
    ticket: { type: 'market', side: 'buy', submitting: false },
    risk: {
      enabled: true,
      kill_switch: { active: false, reason: null },
      limits: {},
      metrics: {},
      decisions: [],
    },
    historyDeals: [],
    runner: {
      enabled: false,
      mode: 'paper',
      running: false,
      interval_s: 0,
      limits: {},
      strategies: [],
      paper: null,
      positions: [],
      decisions: [],
      decision_counts: {},
      last_run_at: null,
      last_error: null,
      report_path: '',
    },
    intel: {
      enabled: true,
      advisory_only: true,
      llm: { enabled: false, available: false, provider: 'anthropic', model: '', effort: '' },
      limits: { lookback_bars: 120, market_timeframe: 'H1' },
      reports: { total: 0, daily_brief: 0, trade_review: 0, latest_brief: null, latest_review: null },
      models: [],
      report_dir: '',
      model_dir: '',
      items: [],
      selectedId: null,
    },
  };

  const $ = (id) => document.getElementById(id);

  function digitsFor(symbol) {
    const condition = state.conditions[symbol];
    return condition && typeof condition.point_digits === 'number' ? condition.point_digits : 5;
  }

  function fmtPrice(value, symbol) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
    return Number(value).toFixed(digitsFor(symbol));
  }

  function fmtSpread(spread, symbol) {
    if (spread === null || spread === undefined) return '—';
    const points = Number(spread) / Math.pow(10, -digitsFor(symbol));
    return points >= 100 ? points.toFixed(0) : points.toFixed(1);
  }

  function fmtMoney(value) {
    if (value === null || value === undefined || value === '') return '—';
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    return number.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function fmtDateTime(value) {
    if (!value) return '—';
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString([], { hour12: false });
  }

  function fmtUtc(ts) {
    if (ts === null || ts === undefined) return '—';
    const date = new Date(Number(ts) * 1000);
    return Number.isNaN(date.getTime())
      ? '—'
      : `${date.toISOString().slice(0, 19).replace('T', ' ')}Z`;
  }

  function showBanner(message) {
    const banner = $('error-banner');
    banner.textContent = message || '';
    banner.classList.toggle('hidden', !message);
  }

  function updateBanner() {
    showBanner(state.accountError || state.candleError || '');
  }

  // -- watchlist ---------------------------------------------------------
  function renderWatchlist() {
    const container = $('watchlist');
    container.textContent = '';
    for (const symbol of state.watchlist) {
      const row = document.createElement('div');
      row.className = 'wl-row';
      row.dataset.symbol = symbol;
      const symbolCell = document.createElement('span');
      symbolCell.className = 'wl-symbol';
      symbolCell.textContent = symbol;
      const bidCell = document.createElement('span');
      bidCell.className = 'wl-bid';
      bidCell.textContent = '—';
      const askCell = document.createElement('span');
      askCell.className = 'wl-ask';
      askCell.textContent = '—';
      const spreadCell = document.createElement('span');
      spreadCell.className = 'wl-spread';
      spreadCell.textContent = '—';
      row.append(symbolCell, bidCell, askCell, spreadCell);
      row.addEventListener('click', () => selectSymbol(symbol));
      container.appendChild(row);
    }
    $('watchlist-count').textContent = `${state.watchlist.length} symbols`;
    updateWatchlistQuotes();
  }

  function updateWatchlistQuotes() {
    for (const row of document.querySelectorAll('.wl-row')) {
      const symbol = row.dataset.symbol;
      row.classList.toggle('selected', symbol === state.selected);
      const bidCell = row.querySelector('.wl-bid');
      const askCell = row.querySelector('.wl-ask');
      const spreadCell = row.querySelector('.wl-spread');
      const quote = state.quotes[symbol];
      if (!quote) {
        bidCell.textContent = '—';
        askCell.textContent = '—';
        spreadCell.textContent = '—';
        bidCell.classList.remove('up', 'down');
        continue;
      }
      const nextBid = fmtPrice(quote.bid, symbol);
      if (bidCell.textContent !== nextBid && bidCell.textContent !== '—') {
        const previous = Number(bidCell.textContent);
        const current = Number(nextBid);
        bidCell.classList.toggle('up', current > previous);
        bidCell.classList.toggle('down', current < previous);
      }
      bidCell.textContent = nextBid;
      askCell.textContent = fmtPrice(quote.ask, symbol);
      spreadCell.textContent = fmtSpread(quote.spread, symbol);
    }
  }

  // -- feed status -------------------------------------------------------
  function updateFeedStatus() {
    const feed = state.feed || {};
    const dot = $('feed-dot');
    const text = $('feed-text');
    dot.classList.remove('ok', 'bad', 'warn');
    if (feed.connected) {
      dot.classList.add('ok');
      text.textContent = 'ticks: live';
    } else if (feed.last_error) {
      dot.classList.add('bad');
      text.textContent = 'ticks: disconnected (retrying)';
    } else {
      dot.classList.add('warn');
      text.textContent = 'ticks: waiting…';
    }
    $('feed-status').title = feed.last_error ? String(feed.last_error) : '';
  }

  // -- account bar + toolbox --------------------------------------------
  function renderAccount() {
    const data = state.account;
    if (!data) return;
    const account = data.account || {};
    const accountState = data.account_state || {};
    const derived = data.derived || {};
    $('acct-balance').textContent = fmtMoney(accountState.balance);
    $('acct-equity').textContent = fmtMoney(accountState.equity);
    $('acct-used').textContent = fmtMoney(accountState.used_margin);
    $('acct-free').textContent = fmtMoney(derived.free_margin);
    const level = derived.margin_level;
    $('acct-margin-level').textContent =
      level === null || level === undefined ? '—' : `${Number(level).toLocaleString(undefined, { maximumFractionDigits: 2 })}%`;
    $('acct-leverage').textContent = account.leverage ? `1:${account.leverage}` : '—';
    const badge = $('acct-badge');
    badge.textContent = account.is_demo ? 'DEMO' : 'REAL';
    badge.classList.toggle('demo', !!account.is_demo);
    $('acct-id').textContent =
      `#${account.account_id || ''} · ${account.account_type || ''} · ${account.currency || ''}`;
  }

  function buildTable(headers, rows) {
    const table = document.createElement('table');
    table.className = 'data';
    const head = document.createElement('thead');
    const headRow = document.createElement('tr');
    for (const title of headers) {
      const th = document.createElement('th');
      th.textContent = title;
      headRow.appendChild(th);
    }
    head.appendChild(headRow);
    table.appendChild(head);
    const body = document.createElement('tbody');
    for (const cells of rows) {
      const tr = document.createElement('tr');
      for (const cell of cells) {
        const td = document.createElement('td');
        if (cell instanceof Node) {
          td.appendChild(cell);
        } else {
          td.textContent = cell === null || cell === undefined || cell === '' ? '—' : String(cell);
        }
        tr.appendChild(td);
      }
      body.appendChild(tr);
    }
    table.appendChild(body);
    return table;
  }

  function tradingHasSnapshot() {
    const feed = (state.trading && state.trading.feed) || {};
    return !!feed.snapshot_at;
  }

  function currentPositions() {
    if (tradingHasSnapshot()) return state.trading.positions || [];
    const data = state.account;
    return (data && data.positions) || [];
  }

  function currentOrders() {
    if (tradingHasSnapshot()) return state.trading.orders || [];
    const data = state.account;
    return (data && data.orders) || [];
  }

  function actionButton(label, action, data) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'action-btn';
    button.textContent = label;
    button.dataset.action = action;
    for (const [key, value] of Object.entries(data || {})) {
      button.dataset[key] = value === null || value === undefined ? '' : String(value);
    }
    button.disabled = !(state.trading && state.trading.enabled);
    return button;
  }

  function summarizeRequest(request) {
    if (!request || typeof request !== 'object') return '';
    const parts = [];
    if (request.instrument) parts.push(request.instrument);
    if (request.side) parts.push(request.side);
    if (request.type) parts.push(request.type);
    if (request.volume !== undefined && request.volume !== null) parts.push(`vol ${request.volume}`);
    if (request.price !== undefined && request.price !== null) parts.push(`@ ${request.price}`);
    if (request.position_id !== undefined && request.position_id !== null) parts.push(`pos ${request.position_id}`);
    if (request.order_id !== undefined && request.order_id !== null) parts.push(`order ${request.order_id}`);
    if (request.close_by_position_id !== undefined && request.close_by_position_id !== null) {
      parts.push(`by ${request.close_by_position_id}`);
    }
    if (request.stop_loss_price !== undefined && request.stop_loss_price !== null) {
      parts.push(`SL ${request.stop_loss_price}`);
    }
    if (request.take_profit_price !== undefined && request.take_profit_price !== null) {
      parts.push(`TP ${request.take_profit_price}`);
    }
    return parts.join(' ');
  }

  function renderToolbox() {
    const container = $('toolbox-body');
    container.textContent = '';
    const data = state.account;
    const tab = state.toolboxTab;
    document.querySelectorAll('#tb-tabs button').forEach((button) => {
      button.classList.toggle('active', button.dataset.tab === tab);
    });
    const positions = currentPositions();
    const orders = currentOrders();
    const operations = (state.trading && state.trading.operations) || [];
    const deals = state.historyDeals || [];
    $('count-positions').textContent = String(positions.length);
    $('count-orders').textContent = String(orders.length);
    if ($('count-deals')) $('count-deals').textContent = String(deals.length);
    if ($('count-history')) $('count-history').textContent = String(operations.length);
    if ($('count-strategies')) {
      $('count-strategies').textContent = String(((state.runner && state.runner.strategies) || []).length);
    }
    if ($('count-intel')) {
      $('count-intel').textContent = String(((state.intel && state.intel.reports) || {}).total || 0);
    }
    if (tab === 'runner') {
      renderRunner(container);
      return;
    }
    if (tab === 'intel') {
      renderIntel(container);
      return;
    }
    if (!data && !tradingHasSnapshot()) {
      const loading = document.createElement('div');
      loading.className = 'empty';
      loading.textContent = 'Loading…';
      container.appendChild(loading);
      return;
    }
    if (tab === 'deals') {
      if (!deals.length) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.textContent = 'No deals yet. Use Reconcile to load history.';
        container.appendChild(empty);
        return;
      }
      container.appendChild(buildTable(
        ['Time', 'Deal', 'Order', 'Symbol', 'Type', 'Side', 'Volume', 'Price', 'Profit', 'Commission'],
        deals.map((item) => {
          const deal = item.deal || {};
          const profit = deal.profit && typeof deal.profit === 'object' ? deal.profit.amount : deal.profit;
          return [
            fmtDateTime(item.event_time), deal.deal_id, deal.order_id, deal.instrument, deal.type,
            deal.direction, deal.volume, deal.price, profit, deal.commission,
          ];
        }),
      ));
      return;
    }
    if (tab === 'history') {
      if (!operations.length) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.textContent = 'No submitted operations yet.';
        container.appendChild(empty);
        return;
      }
      container.appendChild(buildTable(
        ['Created', 'Request', 'Summary', 'Status', 'Operation', 'Error'],
        operations.map((op) => [
          fmtDateTime(op.created_at ? new Date(op.created_at * 1000).toISOString() : null),
          op.request_type,
          summarizeRequest(op.request),
          op.status,
          op.operation_id,
          op.error_message,
        ]),
      ));
      return;
    }
    const rows = tab === 'positions' ? positions : orders;
    if (!rows.length) {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = tab === 'positions' ? 'No open positions.' : 'No pending orders.';
      container.appendChild(empty);
      return;
    }
    if (tab === 'positions') {
      container.appendChild(buildTable(
        ['Position', 'Symbol', 'Side', 'Volume', 'Open price', 'State', 'Opened', 'Actions'],
        rows.map((p) => [
          p.position_id, p.instrument, p.direction, p.volume, p.open_price, p.state, fmtDateTime(p.create_time),
          actionButton('Close', 'close-position', {
            id: p.position_id, instrument: p.instrument, direction: p.direction, volume: p.volume,
          }),
        ]),
      ));
    } else {
      container.appendChild(buildTable(
        ['Order', 'Type', 'Symbol', 'Side', 'Volume', 'Price', 'SL', 'TP', 'State', 'Created', 'Actions'],
        rows.map((o) => {
          const actions = document.createElement('span');
          actions.append(
            actionButton('Modify', 'modify-order', {
              id: o.order_id, price: o.price, sl: o.stop_loss_price, tp: o.take_profit_price,
            }),
            actionButton('Cancel', 'cancel-order', { id: o.order_id }),
          );
          return [
            o.order_id, o.order_type, o.instrument, o.direction, o.volume, o.price,
            o.stop_loss_price, o.take_profit_price, o.state, fmtDateTime(o.create_time), actions,
          ];
        }),
      ));
    }
  }

  function runnerButton(label, action) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'action-btn';
    button.textContent = label;
    button.dataset.action = action;
    return button;
  }

  function renderRunner(container) {
    const runner = state.runner || {};
    const mode = runner.mode || 'paper';
    const header = document.createElement('div');
    header.className = 'runner-bar';
    const info = document.createElement('span');
    info.className = 'runner-info';
    info.textContent =
      `Mode: ${mode} · Auto: ${runner.enabled ? 'on' : 'off'} · ` +
      `Interval: ${runner.interval_s ?? '—'}s · Last run: ${runner.last_run_at ? fmtUtc(runner.last_run_at) : 'never'}`;
    const actions = document.createElement('span');
    actions.className = 'runner-actions';
    actions.append(runnerButton('Run now', 'runner-run'), runnerButton('Write report', 'runner-report'));
    header.append(info, actions);
    container.appendChild(header);
    if (runner.last_error) {
      const error = document.createElement('div');
      error.className = 'runner-error';
      error.textContent = runner.last_error;
      container.appendChild(error);
    }
    const paper = runner.paper && runner.paper.stats ? runner.paper.stats : null;
    if (paper) {
      const stats = document.createElement('div');
      stats.className = 'runner-stats';
      const pct = (value) => (value === null || value === undefined ? '—' : `${value}%`);
      stats.textContent =
        `Paper ${paper.currency || ''} · equity ${fmtMoney(paper.equity)} · balance ${fmtMoney(paper.balance)} · ` +
        `free ${fmtMoney(paper.free_margin)} · return ${pct(paper.total_return_pct)} · ` +
        `max DD ${pct(paper.max_drawdown_pct)} · trades ${paper.trades ?? 0} · open ${paper.open_positions ?? 0} · ` +
        `win ${pct(paper.win_rate_pct)}`;
      container.appendChild(stats);
    }
    const section = (title) => {
      const element = document.createElement('div');
      element.className = 'runner-section';
      element.textContent = title;
      return element;
    };
    const strategies = runner.strategies || [];
    container.appendChild(section('Strategies'));
    if (strategies.length) {
      container.appendChild(buildTable(
        ['Strategy', 'Symbol', 'TF', 'Last bar', 'Signal', 'Action', 'Last run', 'Error'],
        strategies.map((item) => [
          item.label, item.symbol, item.timeframe,
          item.last_bar_ts ? fmtUtc(item.last_bar_ts) : '—',
          item.last_signal, item.last_action,
          item.last_run_at ? fmtUtc(item.last_run_at) : '—',
          item.last_error,
        ]),
      ));
    } else {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = 'No strategies configured. Set RUNNER_STRATEGIES=SYMBOL:TIMEFRAME:FAMILY/NAME.';
      container.appendChild(empty);
    }
    const positions = runner.positions || [];
    if (positions.length) {
      container.appendChild(section('Runner positions'));
      if (mode === 'demo') {
        container.appendChild(buildTable(
          ['Strategy', 'Symbol', 'Position', 'Side', 'Volume', 'Status', 'Operation'],
          positions.map((position) => [
            position.strategy, position.instrument, position.position_id, position.side,
            position.volume, position.status, position.operation_id,
          ]),
        ));
      } else {
        container.appendChild(buildTable(
          ['#', 'Strategy', 'Symbol', 'Side', 'Volume', 'Entry', 'SL', 'TP', 'Unrealized'],
          positions.map((position) => [
            position.position_id, position.strategy, position.instrument, position.side,
            position.volume, position.entry_price, position.stop_loss_price,
            position.take_profit_price, position.unrealized_profit,
          ]),
        ));
      }
    }
    const decisions = runner.decisions || [];
    container.appendChild(section('Recent decisions'));
    if (decisions.length) {
      container.appendChild(buildTable(
        ['Time', 'Strategy', 'Signal', 'Action', 'OK', 'Vol', 'Price', 'Reasons', 'Ref'],
        decisions.slice(0, 25).map((decision) => [
          fmtUtc(decision.ts), decision.strategy, decision.signal, decision.action,
          decision.approved ? 'yes' : 'no', decision.volume, decision.price,
          (decision.reasons || []).join('; '), decision.reference,
        ]),
      ));
    } else {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = 'No runner decisions yet.';
      container.appendChild(empty);
    }
  }

  function intelButton(label, action, data) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'action-btn';
    button.textContent = label;
    button.dataset.action = action;
    for (const [key, value] of Object.entries(data || {})) {
      button.dataset[key] = value === null || value === undefined ? '' : String(value);
    }
    return button;
  }

  function renderIntel(container) {
    const intel = state.intel || {};
    const llm = intel.llm || {};
    const reports = intel.reports || {};
    const header = document.createElement('div');
    header.className = 'runner-bar';
    const info = document.createElement('span');
    info.className = 'runner-info';
    const llmState = llm.enabled
      ? (llm.available ? `enabled (${llm.model || 'model'}, effort ${llm.effort || '—'})` : 'enabled but SDK unavailable')
      : 'disabled (deterministic)';
    info.textContent =
      `Read-only intelligence · LLM: ${llmState} · Lookback: ${(intel.limits || {}).lookback_bars || '—'} bars ` +
      `(${(intel.limits || {}).market_timeframe || '—'}) · Reports: ${reports.total || 0} ` +
      `(briefs ${reports.daily_brief || 0}, reviews ${reports.trade_review || 0})`;
    const actions = document.createElement('span');
    actions.className = 'runner-actions';
    const llmToggleLabel = document.createElement('label');
    llmToggleLabel.className = 'intel-llm-toggle';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.id = 'intel-llm-toggle';
    checkbox.disabled = !(intel.enabled && llm.enabled && llm.available);
    checkbox.checked = !!(intel.enabled && llm.enabled && llm.available);
    llmToggleLabel.append(checkbox, document.createTextNode('Use LLM'));
    actions.append(
      llmToggleLabel,
      intelButton('Daily brief', 'intel-brief'),
      intelButton('Trade review', 'intel-review'),
    );
    header.append(info, actions);
    container.appendChild(header);
    if (!intel.enabled) {
      const note = document.createElement('div');
      note.className = 'intel-note';
      note.textContent = 'Intelligence is disabled. Set INTEL_ENABLED=1 to generate reports.';
      container.appendChild(note);
    }
    if (llm.enabled && !llm.available) {
      const note = document.createElement('div');
      note.className = 'intel-note';
      note.textContent =
        'The optional anthropic package is not installed; reports fall back to deterministic output.';
      container.appendChild(note);
    }
    const models = intel.models || [];
    const modelSection = document.createElement('div');
    modelSection.className = 'runner-section';
    modelSection.textContent = `Promoted models (${models.length})`;
    container.appendChild(modelSection);
    if (models.length) {
      container.appendChild(buildTable(
        ['Instrument', 'TF', 'Horizon', 'Threshold', 'Promoted', 'Test Sharpe', 'Test return'],
        models.map((model) => {
          const test = ((model.promotion || {}).test) || {};
          return [
            model.instrument, model.timeframe, model.horizon, model.confidence_threshold,
            model.promoted_at ? fmtUtc(model.promoted_at) : '—',
            test.sharpe === undefined ? '—' : Number(test.sharpe).toFixed(2),
            test.total_return === undefined ? '—' : `${(Number(test.total_return) * 100).toFixed(1)}%`,
          ];
        }),
      ));
    } else {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = 'No promoted ML models yet. Run python -m smart_trader.intelligence train.';
      container.appendChild(empty);
    }
    const items = intel.items || [];
    const reportsSection = document.createElement('div');
    reportsSection.className = 'runner-section';
    reportsSection.textContent = `Recent reports (${items.length})`;
    container.appendChild(reportsSection);
    if (!items.length) {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = 'No intelligence reports yet. Use Daily brief or Trade review.';
      return;
    }
    const selected = items.find((item) => String(item.id) === String(intel.selectedId)) || items[0];
    container.appendChild(buildTable(
      ['Time', 'Kind', 'Mode', 'Model', 'View'],
      items.slice(0, 10).map((item) => [
        item.generated_at, item.kind, item.mode, item.model || '—',
        intelButton('View', 'intel-view', { id: item.id }),
      ]),
    ));
    if (selected) {
      const meta = document.createElement('div');
      meta.className = 'intel-note';
      meta.textContent =
        `${selected.kind} · ${selected.generated_at} · mode ${selected.mode}` +
        (selected.llm_error ? ` · LLM fallback: ${selected.llm_error}` : '') +
        (selected.path ? ` · ${selected.path}` : '');
      container.appendChild(meta);
      const pre = document.createElement('pre');
      pre.className = 'intel-report';
      pre.textContent = selected.content_md || '';
      container.appendChild(pre);
    }
  }

  async function refreshIntel() {
    try {
      const [status, reports] = await Promise.all([
        tradingRequest('/api/intel/status', { cache: 'no-store' }),
        tradingRequest('/api/intel/reports?limit=10', { cache: 'no-store' }),
      ]);
      state.intel = { ...state.intel, ...(status || {}), items: (reports && reports.reports) || [] };
      if ($('count-intel')) {
        $('count-intel').textContent = String(((state.intel.reports) || {}).total || 0);
      }
      if (state.toolboxTab === 'intel') renderToolbox();
    } catch (error) {
      // Informational panel: keep the last known intelligence status.
    }
  }

  async function runIntel(kind) {
    const llm = state.intel.llm || {};
    const toggle = $('intel-llm-toggle');
    const useLlm = !!(toggle && toggle.checked && llm.enabled && llm.available);
    setTicketMessage(kind === 'brief' ? 'Generating daily brief…' : 'Generating trade review…', 'ok');
    try {
      const url = kind === 'brief' ? '/api/intel/brief' : '/api/intel/review';
      const data = await tradingRequest(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(useLlm ? { use_llm: true } : {}),
      });
      state.intel.selectedId = data.id ?? null;
      const mode = data.mode === 'llm' ? `LLM (${data.model || 'model'})` : 'deterministic';
      const fallback = data.llm_error ? ` · LLM fallback: ${data.llm_error}` : '';
      setTicketMessage(
        `${kind === 'brief' ? 'Daily brief' : 'Trade review'} saved · ${mode}${fallback}` +
        (data.path ? ` · ${data.path}` : ''),
        data.llm_error ? 'error' : 'ok',
      );
      await refreshIntel();
    } catch (error) {
      setTicketMessage(`Intelligence request failed: ${error.message || error}`, 'error');
    }
  }

  async function refreshAccount() {
    try {
      const response = await fetch('/api/account');
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      state.account = data;
      state.accountError = data.stale ? (data.error || 'Account data may be stale.') : null;
      renderAccount();
      renderToolbox();
    } catch (error) {
      state.accountError = String(error.message || error);
      renderToolbox();
    }
    updateBanner();
  }

  // -- trading -----------------------------------------------------------
  let tradingSocket = null;
  let tradingTimer = null;

  function updateModeBadge() {
    const badge = $('desk-mode');
    if (!badge) return;
    const enabled = !!(state.trading && state.trading.enabled);
    badge.textContent = enabled ? 'TRADING ENABLED' : 'READ-ONLY';
    badge.classList.toggle('live', enabled);
  }

  function updateTradingFeedStatus() {
    const feed = (state.trading && state.trading.feed) || {};
    const dot = $('events-dot');
    const text = $('events-text');
    if (!dot || !text) return;
    dot.classList.remove('ok', 'bad', 'warn');
    if (feed.connected && feed.snapshot_at) {
      dot.classList.add('ok');
      text.textContent = 'trading: live';
    } else if (feed.connected) {
      dot.classList.add('warn');
      text.textContent = 'trading: syncing…';
    } else if (feed.last_error) {
      dot.classList.add('bad');
      text.textContent = 'trading: disconnected (retrying)';
    } else {
      dot.classList.add('warn');
      text.textContent = 'trading: connecting…';
    }
    $('events-status').title = feed.last_error ? String(feed.last_error) : '';
  }

  function setTicketMessage(message, kind) {
    const box = $('ticket-message');
    if (!box) return;
    box.textContent = message || '';
    box.classList.toggle('ok', kind === 'ok');
    box.classList.toggle('error', kind === 'error');
  }

  function ticketSymbol() {
    const select = $('ticket-symbol');
    return (select && select.value) || state.selected || '';
  }

  function prefillTicketPrice() {
    const symbol = ticketSymbol();
    const quote = state.quotes[symbol];
    if (!quote) return;
    const digits = digitsFor(symbol);
    const raw = state.ticket.side === 'buy' ? quote.ask : quote.bid;
    if (Number.isFinite(Number(raw))) $('ticket-price').value = Number(raw).toFixed(digits);
  }

  function updateTicketQuote() {
    const symbol = ticketSymbol();
    const hint = $('ticket-quote-hint');
    if (!hint) return;
    const quote = state.quotes[symbol];
    const condition = state.conditions[symbol] || {};
    if (quote) {
      hint.textContent =
        `Bid ${fmtPrice(quote.bid, symbol)} · Ask ${fmtPrice(quote.ask, symbol)} · ` +
        `spread ${fmtSpread(quote.spread, symbol)} pts`;
    } else {
      const mode = condition.exec_mode ? ` · execution ${condition.exec_mode}` : '';
      hint.textContent = `Waiting for a quote${mode}`;
    }
  }

  function updateTicketSubmitState() {
    const enabled = !!(state.trading && state.trading.enabled);
    const killSwitch = !!(state.risk && state.risk.kill_switch && state.risk.kill_switch.active);
    const submitting = !!state.ticket.submitting;
    const button = $('ticket-submit');
    if (!button) return;
    const symbol = ticketSymbol();
    button.disabled = !enabled || killSwitch || submitting || !symbol;
    const type = state.ticket.type;
    button.textContent = submitting
      ? 'Submitting…'
      : (type === 'market' ? 'Place market order' : `Place ${type} order`);
    const note = $('ticket-disabled-note');
    if (note) {
      let text = '';
      if (!enabled) text = 'Trading is disabled. Set DESK_TRADING_ENABLED=1 to submit orders.';
      else if (killSwitch) {
        text = 'Kill switch is active: new orders are blocked (closing and cancelling remain allowed).';
      }
      note.textContent = text;
      note.classList.toggle('hidden', !text);
    }
    const status = $('ticket-status');
    if (status) {
      status.textContent = !enabled ? 'Order entry off' : (killSwitch ? 'Kill switch active' : 'Order entry on');
    }
  }

  function updateTicketFields() {
    const select = $('ticket-symbol');
    const symbol = ticketSymbol();
    const condition = state.conditions[symbol] || {};
    if (select && symbol && select.value !== symbol) select.value = symbol;
    const digits = digitsFor(symbol);
    const volumeInput = $('ticket-volume');
    if (condition.volume_min !== undefined && condition.volume_min !== null) volumeInput.min = String(condition.volume_min);
    if (condition.volume_max !== undefined && condition.volume_max !== null) volumeInput.max = String(condition.volume_max);
    if (condition.volume_step !== undefined && condition.volume_step !== null) volumeInput.step = String(condition.volume_step);
    if (!volumeInput.value) {
      volumeInput.value = condition.volume_min !== undefined && condition.volume_min !== null
        ? String(condition.volume_min) : '0.01';
    }
    $('ticket-volume-hint').textContent = condition.volume_min !== undefined && condition.volume_min !== null
      ? `min ${condition.volume_min} · max ${condition.volume_max ?? '—'} · step ${condition.volume_step ?? '—'}`
      : 'Volume in lots';
    const step = Math.pow(10, -digits).toFixed(digits);
    const priceInput = $('ticket-price');
    priceInput.step = step;
    $('ticket-sl').step = step;
    $('ticket-tp').step = step;
    const pending = state.ticket.type !== 'market';
    $('ticket-price-field').classList.toggle('hidden', !pending);
    if (pending && !priceInput.value) prefillTicketPrice();
    updateTicketQuote();
    updateTicketSubmitState();
  }

  function populateTicketSymbols() {
    const select = $('ticket-symbol');
    if (!select) return;
    select.textContent = '';
    for (const symbol of state.watchlist) {
      const option = document.createElement('option');
      option.value = symbol;
      option.textContent = symbol;
      select.appendChild(option);
    }
    if (state.selected) select.value = state.selected;
    updateTicketFields();
  }

  function syncTicketSymbolSelection(symbol) {
    const select = $('ticket-symbol');
    if (!select) return;
    if (symbol && Array.from(select.options).some((option) => option.value === symbol)) {
      select.value = symbol;
    }
    $('ticket-price').value = '';
    updateTicketFields();
  }

  async function tradingRequest(url, options) {
    const response = await fetch(url, options);
    let data = {};
    try {
      data = await response.json();
    } catch (error) {
      data = {};
    }
    if (!response.ok) {
      const detail = typeof data.detail === 'string' ? data.detail : '';
      throw new Error(data.error || detail || `HTTP ${response.status}`);
    }
    return data;
  }

  function submittedText(data, fallback) {
    const op = data.operation_id ? `operation ${data.operation_id}` : 'operation id pending';
    const suffix = data.duplicate ? ' (duplicate idempotency key)' : '';
    return `${fallback}: ${op} — ${data.status}${suffix}`;
  }

  function applyTradingState(message) {
    state.trading = {
      enabled: !!message.enabled,
      positions: message.positions || [],
      orders: message.orders || [],
      account_state: message.account_state || null,
      feed: message.feed || {},
      operations: message.operations || [],
      version: message.version || 0,
      updated_at: message.updated_at || null,
    };
    updateModeBadge();
    updateTradingFeedStatus();
    updateTicketSubmitState();
    renderToolbox();
  }

  async function refreshTradingState() {
    try {
      const data = await tradingRequest('/api/trading/state', { cache: 'no-store' });
      applyTradingState({ type: 'trading_state', ...data });
      await Promise.all([refreshRisk(), refreshHistory(), refreshRunner()]);
    } catch (error) {
      setTicketMessage(`Trading state unavailable: ${error.message || error}`, 'error');
    }
  }

  // -- risk gates, kill switch and reconciliation ------------------------
  function updateRequiredField(inputId, labelId, base, required) {
    const input = $(inputId);
    const label = $(labelId);
    if (input) {
      input.required = !!required;
      input.placeholder = required ? 'required' : 'optional';
    }
    if (label) label.textContent = required ? `${base} *` : base;
  }

  function updateRiskUi() {
    const risk = state.risk || {};
    const killSwitch = risk.kill_switch || {};
    const button = $('kill-switch');
    if (button) {
      button.textContent = killSwitch.active ? 'Kill switch ON' : 'Kill switch';
      button.classList.toggle('active', !!killSwitch.active);
      button.title = killSwitch.active
        ? `Kill switch active${killSwitch.reason ? `: ${killSwitch.reason}` : ''}`
        : 'Activate the emergency kill switch (blocks new orders)';
    }
    const limits = risk.limits || {};
    updateRequiredField('ticket-sl', 'ticket-sl-label', 'Stop loss', limits.require_stop_loss);
    updateRequiredField('ticket-tp', 'ticket-tp-label', 'Take profit', limits.require_take_profit);
    updateTicketSubmitState();
  }

  async function refreshRisk() {
    try {
      const data = await tradingRequest('/api/risk', { cache: 'no-store' });
      state.risk = data || state.risk;
      updateRiskUi();
    } catch (error) {
      // Keep the last known risk status; submission errors surface through the ticket.
    }
  }

  async function refreshHistory() {
    try {
      const data = await tradingRequest('/api/trading/history?kind=deals&limit=100', { cache: 'no-store' });
      state.historyDeals = data.items || [];
      renderToolbox();
    } catch (error) {
      // History is informational only.
    }
  }

  async function toggleKillSwitch() {
    const active = !!(state.risk && state.risk.kill_switch && state.risk.kill_switch.active);
    const next = !active;
    const message = next
      ? 'Activate the kill switch? New market and pending orders will be blocked; closing and cancelling remain allowed.'
      : 'Deactivate the kill switch and allow new orders again?';
    if (!window.confirm(message)) return;
    try {
      const data = await tradingRequest('/api/risk/kill-switch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ active: next }),
      });
      state.risk = data;
      updateRiskUi();
      setTicketMessage(next ? 'Kill switch activated.' : 'Kill switch deactivated.', next ? 'error' : 'ok');
    } catch (error) {
      setTicketMessage(`Kill switch update failed: ${error.message || error}`, 'error');
    }
  }

  async function reconcileNow() {
    try {
      const summary = await tradingRequest('/api/trading/reconcile', { method: 'POST' });
      const snapshot = summary.snapshot || {};
      const history = summary.history || {};
      const operations = summary.operations || {};
      const deals = history.deals && history.deals.saved !== undefined ? history.deals.saved : 0;
      const orders = history.orders && history.orders.saved !== undefined ? history.orders.saved : 0;
      setTicketMessage(
        `Reconciled: snapshot ${snapshot.ok ? 'ok' : 'failed'}, ` +
        `operations checked ${operations.checked || 0}, history deals ${deals} / orders ${orders}.`,
        snapshot.ok ? 'ok' : 'error',
      );
      await refreshTradingState();
    } catch (error) {
      setTicketMessage(`Reconcile failed: ${error.message || error}`, 'error');
    }
  }

  // -- strategy runner ---------------------------------------------------
  async function refreshRunner() {
    try {
      const data = await tradingRequest('/api/runner/status', { cache: 'no-store' });
      state.runner = data || state.runner;
      if ($('count-strategies')) {
        $('count-strategies').textContent = String(((state.runner && state.runner.strategies) || []).length);
      }
      if (state.toolboxTab === 'runner') renderToolbox();
    } catch (error) {
      // Informational panel: keep the last known runner status.
    }
  }

  async function runRunnerNow() {
    setTicketMessage('Running strategies…', 'ok');
    try {
      const data = await tradingRequest('/api/runner/run', { method: 'POST' });
      const actions = data.actions || [];
      const approved = actions.filter((item) => item.approved).length;
      const errors = data.errors || [];
      setTicketMessage(
        `Runner (${data.mode}): evaluated ${data.evaluated || 0}, actions ${actions.length} ` +
        `(${approved} approved), closed ${(data.closed || []).length}` +
        (errors.length ? `, errors ${errors.length}: ${errors[0].error || errors[0]}` : ''),
        errors.length && !actions.length ? 'error' : 'ok',
      );
      await refreshRunner();
    } catch (error) {
      setTicketMessage(`Runner failed: ${error.message || error}`, 'error');
    }
  }

  async function writeRunnerReport() {
    try {
      const data = await tradingRequest('/api/runner/report', { method: 'POST' });
      setTicketMessage(`Runner report written: ${data.path}`, 'ok');
      await refreshRunner();
    } catch (error) {
      setTicketMessage(`Report failed: ${error.message || error}`, 'error');
    }
  }

  function connectTrading() {
    if (tradingSocket && (tradingSocket.readyState === WebSocket.OPEN || tradingSocket.readyState === WebSocket.CONNECTING)) {
      return;
    }
    const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
    const socket = new WebSocket(`${scheme}://${location.host}/ws/trading`);
    tradingSocket = socket;
    socket.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data);
        if (message && message.type === 'trading_state') applyTradingState(message);
      } catch (error) {
        // Ignore malformed frames.
      }
    };
    socket.onclose = () => {
      if (tradingSocket === socket) tradingSocket = null;
      state.trading = {
        ...(state.trading || {}),
        feed: { ...((state.trading && state.trading.feed) || {}), connected: false },
      };
      updateTradingFeedStatus();
      if (!tradingTimer) {
        tradingTimer = setTimeout(() => {
          tradingTimer = null;
          connectTrading();
        }, QUOTES_RETRY_MS);
      }
    };
    socket.onerror = () => {
      try { socket.close(); } catch (error) { /* ignore */ }
    };
  }

  async function submitTicket(event) {
    event.preventDefault();
    if (state.ticket.submitting) return;
    if (!(state.trading && state.trading.enabled)) {
      setTicketMessage('Trading is disabled. Set DESK_TRADING_ENABLED=1 to submit orders.', 'error');
      return;
    }
    const symbol = ticketSymbol();
    const type = state.ticket.type;
    const side = state.ticket.side;
    const volume = $('ticket-volume').value.trim();
    if (!symbol || !volume) {
      setTicketMessage('Select a symbol and enter a volume.', 'error');
      return;
    }
    const payload = { instrument: symbol, side, volume };
    const sl = $('ticket-sl').value.trim();
    const tp = $('ticket-tp').value.trim();
    const comment = $('ticket-comment').value.trim();
    if (sl) payload.stop_loss_price = sl;
    if (tp) payload.take_profit_price = tp;
    if (comment) payload.comment = comment;
    let url = '/api/trading/positions';
    if (type !== 'market') {
      const price = $('ticket-price').value.trim();
      if (!price) {
        setTicketMessage(`Enter a ${type} price.`, 'error');
        return;
      }
      payload.type = type;
      payload.price = price;
      url = '/api/trading/orders';
    }
    state.ticket.submitting = true;
    updateTicketSubmitState();
    try {
      const data = await tradingRequest(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      setTicketMessage(submittedText(data, `Submitted ${type} ${side} ${symbol} ${volume}`), 'ok');
      await refreshTradingState();
    } catch (error) {
      setTicketMessage(`Order rejected: ${error.message || error}`, 'error');
    } finally {
      state.ticket.submitting = false;
      updateTicketSubmitState();
    }
  }

  async function closePositionAction(dataset) {
    const { id, instrument, direction, volume } = dataset;
    if (!window.confirm(`Close position ${id} (${instrument} ${direction} ${volume}) at market?`)) return;
    const data = await tradingRequest(`/api/trading/positions/${encodeURIComponent(id)}`, { method: 'DELETE' });
    setTicketMessage(submittedText(data, `Close ${instrument} position ${id} submitted`), 'ok');
    await refreshTradingState();
  }

  async function cancelOrderAction(id) {
    if (!window.confirm(`Cancel pending order ${id}?`)) return;
    const data = await tradingRequest(`/api/trading/orders/${encodeURIComponent(id)}`, { method: 'DELETE' });
    setTicketMessage(submittedText(data, `Cancel order ${id} submitted`), 'ok');
    await refreshTradingState();
  }

  async function modifyOrderAction(dataset) {
    const id = dataset.id;
    const price = window.prompt(`New price for order ${id} (blank = keep):`, dataset.price || '');
    if (price === null) return;
    const sl = window.prompt('New stop loss (blank = keep, "-" = remove):', dataset.sl || '');
    if (sl === null) return;
    const tp = window.prompt('New take profit (blank = keep, "-" = remove):', dataset.tp || '');
    if (tp === null) return;
    const payload = {};
    if (price.trim()) payload.price = price.trim();
    for (const [key, value] of [['stop_loss_price', sl], ['take_profit_price', tp]]) {
      const text = value.trim();
      if (!text) continue;
      payload[key] = text === '-' ? null : text;
    }
    if (!Object.keys(payload).length) {
      setTicketMessage('No changes to submit.', 'error');
      return;
    }
    const data = await tradingRequest(`/api/trading/orders/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    setTicketMessage(submittedText(data, `Modify order ${id} submitted`), 'ok');
    await refreshTradingState();
  }

  async function onToolboxClick(event) {
    const button = event.target.closest('button.action-btn');
    if (!button || button.disabled) return;
    const dataset = button.dataset;
    try {
      if (dataset.action === 'close-position') await closePositionAction(dataset);
      else if (dataset.action === 'cancel-order') await cancelOrderAction(dataset.id);
      else if (dataset.action === 'modify-order') await modifyOrderAction(dataset);
      else if (dataset.action === 'runner-run') await runRunnerNow();
      else if (dataset.action === 'runner-report') await writeRunnerReport();
      else if (dataset.action === 'intel-brief') await runIntel('brief');
      else if (dataset.action === 'intel-review') await runIntel('review');
      else if (dataset.action === 'intel-view') {
        state.intel.selectedId = Number(dataset.id);
        renderToolbox();
      }
    } catch (error) {
      setTicketMessage(`Request failed: ${error.message || error}`, 'error');
    }
  }

  function bindTicket() {
    const form = $('order-ticket');
    if (!form) return;
    $('ticket-symbol').addEventListener('change', () => {
      const symbol = $('ticket-symbol').value;
      if (symbol) selectSymbol(symbol);
      $('ticket-price').value = '';
      updateTicketFields();
    });
    document.querySelectorAll('#ticket-type button').forEach((button) => {
      button.addEventListener('click', () => {
        state.ticket.type = button.dataset.type;
        document.querySelectorAll('#ticket-type button').forEach((other) => {
          other.classList.toggle('active', other === button);
        });
        $('ticket-price').value = '';
        updateTicketFields();
      });
    });
    document.querySelectorAll('#ticket-side button').forEach((button) => {
      button.addEventListener('click', () => {
        state.ticket.side = button.dataset.side;
        document.querySelectorAll('#ticket-side button').forEach((other) => {
          other.classList.toggle('active', other === button);
        });
        if (state.ticket.type !== 'market') {
          $('ticket-price').value = '';
          prefillTicketPrice();
        }
        updateTicketFields();
      });
    });
    form.addEventListener('submit', submitTicket);
    $('toolbox-body').addEventListener('click', onToolboxClick);
  }

  // -- chart -------------------------------------------------------------
  function toChartTime(utcSeconds) {
    return Math.floor(utcSeconds - new Date(utcSeconds * 1000).getTimezoneOffset() * 60);
  }

  function initChart() {
    const container = $('chart');
    if (!window.LightweightCharts) {
      container.textContent = 'Chart library failed to load.';
      return;
    }
    const chart = window.LightweightCharts.createChart(container, {
      layout: { background: { color: '#131722' }, textColor: '#d1d4dc' },
      grid: { vertLines: { color: '#1e222d' }, horzLines: { color: '#1e222d' } },
      rightPriceScale: { borderColor: '#2a2e39' },
      timeScale: { borderColor: '#2a2e39', timeVisible: true, secondsVisible: false, rightOffset: 6 },
      crosshair: { mode: window.LightweightCharts.CrosshairMode.Normal },
    });
    const series = chart.addCandlestickSeries({
      upColor: '#26a69a',
      downColor: '#ef5350',
      borderVisible: false,
      wickUpColor: '#26a69a',
      wickDownColor: '#ef5350',
      priceFormat: { type: 'price', precision: 5, minMove: 0.00001 },
    });
    state.chart = chart;
    state.candleSeries = series;
    const resize = () => {
      const rect = container.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        chart.applyOptions({ width: Math.floor(rect.width), height: Math.floor(rect.height) });
      }
    };
    resize();
    if (window.ResizeObserver) new ResizeObserver(resize).observe(container);
    window.addEventListener('resize', resize);
  }

  function updateChartMeta(bars) {
    const meta = $('chart-meta');
    meta.textContent = '';
    if (!bars.length) return;
    const symbol = state.selected;
    const last = bars[bars.length - 1];
    const previous = bars.length > 1 ? bars[bars.length - 2] : null;
    const change = previous ? last.close - previous.close : 0;
    const percent = previous && previous.close ? (change / previous.close) * 100 : 0;
    const tone = change > 0 ? 'up' : change < 0 ? 'down' : '';
    const price = document.createElement('span');
    price.className = tone;
    price.textContent = `Last ${fmtPrice(last.close, symbol)}`;
    const delta = document.createElement('span');
    delta.className = tone;
    delta.textContent =
      `${change >= 0 ? '+' : ''}${fmtPrice(change, symbol)} (${percent >= 0 ? '+' : ''}${percent.toFixed(2)}%)`;
    const range = document.createElement('span');
    range.textContent = `H ${fmtPrice(last.high, symbol)}  L ${fmtPrice(last.low, symbol)}`;
    meta.append(price, delta, range);
  }

  async function loadCandles() {
    const symbol = state.selected;
    const timeframe = state.timeframe;
    if (!symbol) return;
    $('chart-symbol').textContent = symbol;
    try {
      const query = `instrument=${encodeURIComponent(symbol)}&timeframe=${encodeURIComponent(timeframe)}`;
      const response = await fetch(`/api/candles?${query}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      if (symbol !== state.selected || timeframe !== state.timeframe) return; // stale response
      const digits = digitsFor(symbol);
      if (state.candleSeries) {
        state.candleSeries.applyOptions({
          priceFormat: { type: 'price', precision: digits, minMove: Math.pow(10, -digits) },
        });
      }
      const bars = (data.candles || []).map((candle) => ({
        time: toChartTime(candle.t),
        rawTime: candle.t,
        open: candle.o,
        high: candle.h,
        low: candle.l,
        close: candle.c,
      }));
      state.lastBars = bars;
      if (state.candleSeries) {
        state.candleSeries.setData(bars.map((bar) => ({
          time: bar.time, open: bar.open, high: bar.high, low: bar.low, close: bar.close,
        })));
        state.chart.timeScale().fitContent();
      }
      updateChartMeta(bars);
      const lastTime = bars.length ? new Date(bars[bars.length - 1].rawTime * 1000).toLocaleString([], { hour12: false }) : '—';
      $('chart-foot').textContent = `Bars: ${bars.length} · last bar ${lastTime} · times shown in local time`;
      state.candleError = null;
      updateBanner();
    } catch (error) {
      state.candleError = String(error.message || error);
      $('chart-foot').textContent = `Failed to load candles: ${state.candleError}`;
      updateBanner();
    }
  }

  function updateLiveBar() {
    const symbol = state.selected;
    const quote = state.quotes[symbol];
    if (!quote || !state.candleSeries) return;
    const step = TF_SECONDS[state.timeframe];
    if (!step) return;
    const currentOpen = Math.floor(Date.now() / 1000 / step) * step;
    const chartTime = toChartTime(currentOpen);
    const bars = state.lastBars;
    const price = quote.bid;
    if (bars.length && bars[bars.length - 1].time === chartTime) {
      const bar = bars[bars.length - 1];
      bar.high = Math.max(bar.high, price);
      bar.low = Math.min(bar.low, price);
      bar.close = price;
      state.candleSeries.update({ time: bar.time, open: bar.open, high: bar.high, low: bar.low, close: bar.close });
      updateChartMeta(bars);
    } else if (!bars.length || bars[bars.length - 1].time + step === chartTime) {
      const bar = { time: chartTime, rawTime: currentOpen, open: price, high: price, low: price, close: price };
      bars.push(bar);
      state.candleSeries.update({ time: bar.time, open: bar.open, high: bar.high, low: bar.low, close: bar.close });
      updateChartMeta(bars);
    }
  }

  function selectSymbol(symbol) {
    if (!symbol) return;
    const changed = state.selected !== symbol;
    state.selected = symbol;
    syncTicketSymbolSelection(symbol);
    if (!changed) return;
    state.lastBars = [];
    if (state.candleSeries) state.candleSeries.setData([]);
    updateWatchlistQuotes();
    loadCandles();
  }

  function setTimeframe(timeframe) {
    if (!TF_SECONDS[timeframe] || state.timeframe === timeframe) return;
    state.timeframe = timeframe;
    document.querySelectorAll('#tf-tabs button').forEach((button) => {
      button.classList.toggle('active', button.dataset.tf === timeframe);
    });
    state.lastBars = [];
    if (state.candleSeries) state.candleSeries.setData([]);
    loadCandles();
  }

  // -- quotes WebSocket --------------------------------------------------
  function applyQuotesMessage(message) {
    if (!message || message.type !== 'quotes') return;
    state.quotes = message.quotes || {};
    state.feed = message.feed || {};
    updateWatchlistQuotes();
    updateFeedStatus();
    updateTicketQuote();
    updateLiveBar();
  }

  let quotesSocket = null;
  let quotesTimer = null;

  function connectQuotes() {
    if (quotesSocket && (quotesSocket.readyState === WebSocket.OPEN || quotesSocket.readyState === WebSocket.CONNECTING)) {
      return;
    }
    const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
    const socket = new WebSocket(`${scheme}://${location.host}/ws/quotes`);
    quotesSocket = socket;
    socket.onmessage = (event) => {
      try {
        applyQuotesMessage(JSON.parse(event.data));
      } catch (error) {
        // Ignore malformed frames.
      }
    };
    socket.onclose = () => {
      if (quotesSocket === socket) quotesSocket = null;
      state.feed = { ...(state.feed || {}), connected: false };
      updateFeedStatus();
      if (!quotesTimer) {
        quotesTimer = setTimeout(() => {
          quotesTimer = null;
          connectQuotes();
        }, QUOTES_RETRY_MS);
      }
    };
    socket.onerror = () => {
      try { socket.close(); } catch (error) { /* ignore */ }
    };
  }

  // -- init --------------------------------------------------------------
  async function init() {
    initChart();
    document.querySelectorAll('#tf-tabs button').forEach((button) => {
      button.addEventListener('click', () => setTimeframe(button.dataset.tf));
    });
    document.querySelectorAll('#tb-tabs button').forEach((button) => {
      button.addEventListener('click', () => {
        state.toolboxTab = button.dataset.tab;
        renderToolbox();
      });
    });
    renderToolbox();
    updateFeedStatus();
    bindTicket();
    updateModeBadge();
    updateTradingFeedStatus();
    $('kill-switch').addEventListener('click', toggleKillSwitch);
    $('reconcile-btn').addEventListener('click', reconcileNow);
    connectQuotes();
    connectTrading();
    refreshAccount();
    refreshTradingState();
    refreshRisk();
    refreshHistory();
    refreshRunner();
    refreshIntel();
    setInterval(refreshAccount, ACCOUNT_REFRESH_MS);
    setInterval(refreshRisk, 5000);
    setInterval(refreshHistory, 5000);
    setInterval(refreshRunner, 10000);
    setInterval(refreshIntel, 30000);

    try {
      const response = await fetch('/api/instruments');
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      state.instruments = data.instruments || [];
      state.watchlist = data.watchlist || [];
      state.conditions = data.conditions || {};
      if (!state.watchlist.length) {
        showBanner('Watchlist is empty. Check DESK_WATCHLIST and the instrument catalog.');
      }
      state.selected = state.watchlist[0] || null;
      populateTicketSymbols();
      renderWatchlist();
      if (state.selected) await loadCandles();
    } catch (error) {
      showBanner(`Failed to load instruments: ${error.message || error}`);
    }
    setInterval(loadCandles, CHART_REFRESH_MS);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
