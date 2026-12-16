# Quantitative Strategy Research Findings (Initial)

Research date: 2026-12-16. Data comes from the read-only bid/ask candles of the Exness Trader API v1.0.2; no order endpoint was called and no real trading account was connected.

## Research setup

- Instruments: EURUSD, GBPUSD, USDJPY, XAUUSD, USOIL, US30
- Timeframes: H1 (about 25,156 bars per instrument), H4 (6,390–6,504 bars), D1 (1,257–1,263 bars)
- Period: 2022-12-01 ~ 2026-12-16 (up to each instrument's last closed candle)
- Split: train 2022-12-01 ~ 2024-12-01; validation 2024-12-01 ~ 2025-12-01; test 2025-12-01 ~ 2026-12-16
- Execution: signals are generated after the close and filled at the next bar's open; the bid/ask spread at the open is charged as half the spread per position change; overnight swap, commission, slippage, and liquidity impact are not modeled
- Candidates: 75 parameter sets covering SMA trend, Donchian breakout, Bollinger mean reversion, RSI mean reversion, and time-series momentum
- Selection rule: top 3 by cross-instrument mean Sharpe on the training set -> 1 chosen by mean Sharpe on the validation set -> the test set is used only for final out-of-sample evaluation

Full reports and per-symbol data:

- `research/strategy_report.md` — H1
- `research_h4/strategy_report.md` — H4
- `research_d1/strategy_report.md` — D1
- `grid_summary.csv` (cross-instrument summary) and `grid_symbols.csv` (per-instrument detail) in each directory

## Key findings

### 1. The slow H4 trend crossover is the candidate most worth validating further

`trend_sma / sma_50_200` (long when the 50-bar H4 SMA crosses above the 200-bar H4 SMA, short when it crosses below):

| Metric | Train | Validation | Test |
|---|---:|---:|---:|
| Cross-instrument mean Sharpe | 0.28 | 0.15 | 0.37 |
| Test mean return | — | — | 8.1% |
| Test mean max drawdown | — | — | -16.6% |
| Test positive instruments | — | — | 5/6 |
| Test mean trades | — | — | 9.5 |

- Over the same H4 test period the buy-and-hold benchmark had a mean return of 1.5%, mean Sharpe of -0.12, and max drawdown of -19.2%.
- Test per instrument: EURUSD +2.4%, GBPUSD +1.7%, USDJPY -5.5%, XAUUSD +30.2%, USOIL +7.6%, US30 +12.4%.
- Scaling the spread to 2x/3x/5x changed the test mean return to about 8.0%/8.0%/7.8%, so the spread is not the main cost driver for this low-frequency strategy (overnight swap and other costs are still excluded).
- The parameter neighborhood is not perfectly smooth: moving the fast/slow averages to adjacent periods changes the train/validation ranking, so 50/200 should not be treated as a proven optimum.

### 2. H1 does not show an equally clean trend result

- `momentum_ts / momentum_480_25` (about a 20-day lookback, 25 bps threshold): train/validation/test mean Sharpe of 0.03/0.20/0.29, test mean return 6.1%, max drawdown -18.7%, 5/6 instruments positive; but the training Sharpe is almost zero, so this is weak evidence.
- `meanrev_rsi / rsi_21_30_80`: 0.35/0.42/0.09, test mean return 1.8%, max drawdown -9.8%, 4/6 positive; exposure is low and returns are thin.
- The H1 SMA and Bollinger candidates failed the validation/test stability checks. The H1 buy-and-hold benchmark had a test mean Sharpe of -0.13 and a return of 1.4%.

### 3. The D1 sample is too small to base a strategy on

- `bollinger_20_2.5_0.5` had D1 train/validation/test mean Sharpe of 0.52/0.24/0.35, but the test mean return was only 1.5% and trade counts were very low.
- `rsi_14_25_75` looked best on Sharpe at 0.63/0.70/0.48, but its test mean return was -0.6% and US30 produced no trades during the test period; this is small-sample noise and not a basis for live trading.

## Conclusion and next steps

The most reasonable conclusion today is not "we found a reliably profitable strategy", but:

1. **The H4 SMA 50/200 slow trend** is the only candidate that was positive across train, validation, and test and clearly beat buy-and-hold out of sample; it deserves a rolling walk-forward study and demo-account observation.
2. H1 RSI(21, 30/80) and time-series momentum (480h, 25 bps) can stay as secondary research leads, but the evidence is weaker than for the H4 trend.
3. The current backtest lacks overnight swap, commission, slippage, volatility-based position sizing, and portfolio-level correlation constraints; do not risk real money on it directly.
4. Priorities next: rolling (multi-fold) validation, trading-cost/spread stress tests, ATR or volatility-target position sizing, cross-instrument portfolio equity and drawdown constraints, and forward validation on a demo account.
