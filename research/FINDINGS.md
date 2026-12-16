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
- `research_rolling_h4/rolling_report.md` — H4 rolling walk-forward validation
- `research_rolling_h1/rolling_report.md` — H1 rolling walk-forward validation
- `grid_summary.csv` (cross-instrument summary) and `grid_symbols.csv` (per-instrument detail) in each fixed-split directory
- `rolling_grid.csv`, `rolling_selected.csv`, and `rolling_reference.csv` in each rolling directory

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

## Rolling walk-forward validation

4 non-overlapping 6-month test folds were created from 2022-12-01 with an 18-month training window, 6-month validation window, 6-month test window, and 6-month step. The same train-shortlist / validation-selection rule was applied independently in each fold; parameters could therefore change between folds.

| Timeframe / family | Selected | Positive validation folds | Positive test folds | Mean test Sharpe | Mean test return | Mean max drawdown | Parameters chosen |
|---|---:|---:|---:|---:|---:|---:|---|
| H4 meanrev_rsi | 4/4 | 3/4 | 3/4 | 0.67 | 2.1% | -4.5% | rsi_21_30_80 x4 |
| H4 trend_sma | 4/4 | 3/4 | 2/4 | 0.18 | 0.5% | -12.5% | sma_50_200 x4 |
| H4 buy-and-hold benchmark | — | — | 3/4 | 0.41 | 3.8% | -12.2% | fixed |
| H1 meanrev_rsi | 4/4 | 4/4 | 2/4 | 0.21 | 0.7% | -5.3% | rsi_21_20_80 x2, rsi_21_30_80 x2 |
| H1 trend_sma | 4/4 | 3/4 | 1/4 | -0.46 | -3.6% | -14.2% | sma_20_100 x1, sma_20_200 x2, sma_20_50 x1 |
| H1 buy-and-hold benchmark | — | — | 3/4 | 0.41 | 3.8% | -12.5% | fixed |

- **The H4 SMA 50/200 candidate does not survive rolling validation cleanly.** It was selected in all four folds, but its fold test returns were -2.1%, -1.1%, +1.5%, and +3.8%; mean test Sharpe was 0.18 and only 2/4 folds were positive, below the H4 buy-and-hold benchmark (mean test Sharpe 0.41, 3/4 positive folds, mean return 3.8%). The single-split 8.1% test return should be treated as period-dependent.
- **H4 RSI mean reversion is the most consistent family.** `rsi_21_30_80` was selected in all four folds, with test Sharpes 1.33, 1.10, 0.86, and -0.59; mean test return 2.1%, max drawdown -4.5%, and 62.5% positive symbols on average. It still has one negative fold and lower return than buy-and-hold, so it is a lead, not a proven strategy.
- **H1 is weaker.** H1 RSI was selected in all folds with rotated parameters and achieved only 2/4 positive test folds and 0.21 mean test Sharpe; H1 trend was negative. H1 buy-and-hold also beat the strategy families on return.
- H4 `meanrev_bollinger` was selected 4/4 but had only 1/4 positive test folds and -0.5% mean return. Donchian and time-series momentum had negative mean test Sharpes or inconsistent selection.

## Conclusion and next steps

The most reasonable conclusion today is not "we found a reliably profitable strategy", but:

1. **The H4 SMA 50/200 slow trend** was the strongest single-split candidate, but rolling validation materially weakens the case: it was profitable in only 2/4 test folds and underperformed buy-and-hold. Do not prioritize it for paper trading without further evidence.
2. **H4 RSI(21, 30/80)** is the most stable rolling family (same parameters selected in 4/4 folds, 3/4 positive test folds, mean test Sharpe 0.67) and is the better current research lead, though its 2.1% mean test return still trails buy-and-hold and one fold is negative. H1 RSI and momentum remain secondary, weaker leads.
3. The current backtest lacks overnight swap, commission, slippage, volatility-based position sizing, and portfolio-level correlation constraints; do not risk real money on it directly.
4. Priorities next: trading-cost/swap stress tests for the H4 RSI lead, volatility-target or ATR position sizing, a combined portfolio equity curve, and forward validation on a demo account.

