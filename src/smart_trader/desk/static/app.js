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
        td.textContent = cell === null || cell === undefined || cell === '' ? '—' : String(cell);
        tr.appendChild(td);
      }
      body.appendChild(tr);
    }
    table.appendChild(body);
    return table;
  }

  function renderToolbox() {
    const container = $('toolbox-body');
    container.textContent = '';
    const data = state.account;
    const tab = state.toolboxTab;
    document.querySelectorAll('#tb-tabs button').forEach((button) => {
      button.classList.toggle('active', button.dataset.tab === tab);
    });
    $('count-positions').textContent = data ? String((data.positions || []).length) : '0';
    $('count-orders').textContent = data ? String((data.orders || []).length) : '0';
    if (!data) {
      const loading = document.createElement('div');
      loading.className = 'empty';
      loading.textContent = 'Loading…';
      container.appendChild(loading);
      return;
    }
    const rows = tab === 'positions' ? (data.positions || []) : (data.orders || []);
    if (!rows.length) {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = tab === 'positions' ? 'No open positions.' : 'No pending orders.';
      container.appendChild(empty);
      return;
    }
    if (tab === 'positions') {
      container.appendChild(buildTable(
        ['Position', 'Symbol', 'Side', 'Volume', 'Open price', 'State', 'Opened'],
        rows.map((p) => [p.position_id, p.instrument, p.direction, p.volume, p.open_price, p.state, fmtDateTime(p.create_time)]),
      ));
    } else {
      container.appendChild(buildTable(
        ['Order', 'Type', 'Symbol', 'Side', 'Volume', 'Price', 'State', 'Created'],
        rows.map((o) => [o.order_id, o.order_type, o.instrument, o.direction, o.volume, o.price, o.state, fmtDateTime(o.create_time)]),
      ));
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
    if (!symbol || state.selected === symbol) return;
    state.selected = symbol;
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
    connectQuotes();
    refreshAccount();
    setInterval(refreshAccount, ACCOUNT_REFRESH_MS);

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
