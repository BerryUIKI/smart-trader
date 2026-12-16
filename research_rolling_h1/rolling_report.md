# SmartTrader Rolling Walk-Forward Validation Report

## Data and methodology

- Data source: Exness Trader API v1.0.2 (read-only bid/ask candles)
- Instruments: EURUSD, GBPUSD, USDJPY, XAUUSD, USOIL, US30
- Timeframe: H1; total bars: 146832; actual range: 2022-12-01T00:00:00Z ~ 2026-12-16T08:00:00Z
- Folding mode: rolling (fixed-length training window)
- Windows: train=18 months, validation=6 months, test=6 months, step=6 months
- Complete folds: 4; only folds whose full test window fits inside the available data are included.
- Execution: signals are computed from the close price and filled at the next bar's open; there is no lookahead.
- Costs: bid/ask spread at the bar open, charged as half the spread per unit of position change; commission, overnight swap, slippage, and liquidity impact are not modeled.
- Returns are equal-weighted averages across instruments, not a portfolio equity curve; Sharpe and volatility use 252 trading sessions/year.

### Fold windows

| Fold | Train | Validation | Test |
|---|---|---|---|
| 1 | [2022-12-01T00:00:00Z, 2024-06-01T00:00:00Z) | [2024-06-01T00:00:00Z, 2024-12-01T00:00:00Z) | [2024-12-01T00:00:00Z, 2025-06-01T00:00:00Z) |
| 2 | [2023-06-01T00:00:00Z, 2024-12-01T00:00:00Z) | [2024-12-01T00:00:00Z, 2025-06-01T00:00:00Z) | [2025-06-01T00:00:00Z, 2025-12-01T00:00:00Z) |
| 3 | [2023-12-01T00:00:00Z, 2025-06-01T00:00:00Z) | [2025-06-01T00:00:00Z, 2025-12-01T00:00:00Z) | [2025-12-01T00:00:00Z, 2026-06-01T00:00:00Z) |
| 4 | [2024-06-01T00:00:00Z, 2025-12-01T00:00:00Z) | [2025-12-01T00:00:00Z, 2026-06-01T00:00:00Z) | [2026-06-01T00:00:00Z, 2026-12-01T00:00:00Z) |

### Selection rule

Within each family and each fold, candidates are ranked by training cross-instrument mean Sharpe; the top 3 form the shortlist. Among shortlist candidates with positive training Sharpe, the highest validation mean Sharpe is selected. The test window is evaluated once after selection and is never used to choose or tune parameters. Parameters can therefore change from fold to fold.

## Selected strategy by fold and family

| Fold | Family | Strategy | Params | Train Sharpe | Val Sharpe | Test Sharpe | Test mean return | Test max drawdown | Test positive symbols | Test trades |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | breakout_donchian | — | — | — | — | — | — | — | — | — |
| 2 | breakout_donchian | donchian_50_40 | entry=50, exit=40 | 0.08 | 0.14 | 0.19 | 2.0% | -8.3% | 3/6 | 30.3 |
| 3 | breakout_donchian | donchian_50_40 | entry=50, exit=40 | 0.06 | 0.19 | -1.13 | -6.2% | -18.6% | 0/6 | 31.0 |
| 4 | breakout_donchian | donchian_50_20 | entry=50, exit=20 | 0.11 | -0.86 | -0.06 | 1.3% | -9.9% | 2/6 | 44.2 |
| 1 | meanrev_bollinger | bollinger_50_2.5_0.5 | entry_z=2.5, exit_z=0.5, window=50 | 0.75 | -0.44 | -0.10 | -0.9% | -11.3% | 3/6 | 35.7 |
| 2 | meanrev_bollinger | bollinger_50_2.5_0.5 | entry_z=2.5, exit_z=0.5, window=50 | 0.06 | -0.10 | -0.37 | -1.3% | -7.7% | 2/6 | 32.0 |
| 3 | meanrev_bollinger | bollinger_50_2.5_0.5 | entry_z=2.5, exit_z=0.5, window=50 | 0.05 | -0.37 | 0.60 | -0.2% | -12.9% | 4/6 | 35.5 |
| 4 | meanrev_bollinger | — | — | — | — | — | — | — | — | — |
| 1 | meanrev_rsi | rsi_21_20_80 | high=80.0, low=20.0, period=21 | 0.58 | 0.32 | 1.12 | 0.9% | -4.0% | 4/6 | 3.3 |
| 2 | meanrev_rsi | rsi_21_20_80 | high=80.0, low=20.0, period=21 | 0.23 | 1.12 | -0.59 | -0.6% | -2.6% | 1/6 | 2.0 |
| 3 | meanrev_rsi | rsi_21_30_80 | high=80.0, low=30.0, period=21 | 0.37 | 0.06 | 0.68 | 3.3% | -8.3% | 5/6 | 11.7 |
| 4 | meanrev_rsi | rsi_21_30_80 | high=80.0, low=30.0, period=21 | 0.22 | 0.68 | -0.38 | -0.7% | -6.3% | 2/6 | 13.3 |
| 1 | momentum_ts | momentum_240_0 | lookback=240, threshold_bps=0 | 0.06 | -0.06 | -0.24 | -1.1% | -12.8% | 3/6 | 76.0 |
| 2 | momentum_ts | momentum_24_25 | lookback=24, threshold_bps=25 | 0.21 | 0.30 | 0.55 | 4.5% | -8.1% | 3/6 | 91.8 |
| 3 | momentum_ts | momentum_480_10 | lookback=480, threshold_bps=10 | 0.02 | 0.27 | 0.08 | 9.9% | -14.2% | 3/6 | 30.8 |
| 4 | momentum_ts | momentum_480_10 | lookback=480, threshold_bps=10 | 0.16 | 0.08 | 0.15 | -3.7% | -13.7% | 3/6 | 32.2 |
| 1 | trend_sma | sma_20_50 | fast=20, slow=50 | 0.05 | 0.04 | -0.16 | -4.0% | -13.2% | 2/6 | 64.7 |
| 2 | trend_sma | sma_20_200 | fast=20, slow=200 | 0.62 | 0.24 | -0.55 | -2.1% | -10.4% | 2/6 | 27.5 |
| 3 | trend_sma | sma_20_100 | fast=20, slow=100 | 0.29 | 0.31 | -1.20 | -13.2% | -22.3% | 1/6 | 45.2 |
| 4 | trend_sma | sma_20_200 | fast=20, slow=200 | 0.19 | -0.59 | 0.06 | 4.8% | -10.9% | 3/6 | 26.5 |

## Family stability across folds

| Family | Folds selected | Positive validation folds | Positive test folds | Mean test Sharpe | Median test Sharpe | Mean test return | Mean test max drawdown | Mean positive symbols | Selection counts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| breakout_donchian | 3/4 | 2/3 | 2/3 | -0.33 | -0.06 | -1.0% | -12.2% | 27.8% | donchian_50_20 x1, donchian_50_40 x2 |
| meanrev_bollinger | 3/4 | 0/3 | 0/3 | 0.04 | -0.10 | -0.8% | -10.6% | 50.0% | bollinger_50_2.5_0.5 x3 |
| meanrev_rsi | 4/4 | 4/4 | 2/4 | 0.21 | 0.15 | 0.7% | -5.3% | 50.0% | rsi_21_20_80 x2, rsi_21_30_80 x2 |
| momentum_ts | 4/4 | 3/4 | 2/4 | 0.13 | 0.12 | 2.4% | -12.2% | 50.0% | momentum_240_0 x1, momentum_24_25 x1, momentum_480_10 x2 |
| trend_sma | 4/4 | 3/4 | 1/4 | -0.46 | -0.36 | -3.6% | -14.2% | 33.3% | sma_20_100 x1, sma_20_200 x2, sma_20_50 x1 |

## Fixed reference strategy: trend_sma/sma_50_200

The reference is evaluated on every fold's test window without reselecting parameters so its stability can be compared with the per-fold selection rule.

| Fold | Train Sharpe | Val Sharpe | Test Sharpe | Test mean return | Test max drawdown | Test positive symbols | Test trades |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | -0.70 | 0.44 | 0.17 | 2.4% | -11.1% | 3/6 | 19.8 |
| 2 | 0.09 | 0.17 | -0.68 | -3.7% | -11.8% | 2/6 | 22.7 |
| 3 | 0.09 | -0.68 | -0.35 | -2.3% | -16.5% | 3/6 | 20.5 |
| 4 | 0.00 | -0.35 | 0.30 | 4.4% | -11.9% | 3/6 | 20.8 |

Reference summary: mean test Sharpe -0.14, positive test folds 2/4, mean test return 0.2%, mean test max drawdown -12.9%, mean positive symbols 45.8%.

## Buy-and-hold benchmark

| Fold | Test Sharpe | Test mean return | Test max drawdown | Test positive symbols |
|---|---:|---:|---:|---:|
| 1 | 0.61 | 2.6% | -13.5% | 3/6 |
| 2 | 1.19 | 7.6% | -9.1% | 4/6 |
| 3 | 0.74 | 11.3% | -13.3% | 6/6 |
| 4 | -0.88 | -6.2% | -14.3% | 1/6 |

Benchmark summary: mean test Sharpe 0.41, positive test folds 3/4, mean test return 3.8%, mean test max drawdown -12.5%.

## Interpretation and risk boundaries

- The rolling selection result is the actual deployable research estimate: parameters are chosen only from data available before each test window.
- Parameters may change across folds; selection counts show how often each parameter set wins. A family with a positive mean across folds but unstable selection is weaker evidence than a consistently selected parameter set.
- Fold windows partially reuse earlier data for later training windows; test windows are non-overlapping only when the step is at least the test length. Results are still subject to multiple testing across candidates, families, and instruments.
- The backtest does not model overnight swap, commission, slippage, gaps, volatility-based position sizing, or portfolio correlation/drawdown limits. Treat these results as research signals, not a promise of returns or a basis for live trading.
