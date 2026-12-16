# SmartTrader Rolling Walk-Forward Validation Report

## Data and methodology

- Data source: Exness Trader API v1.0.2 (read-only bid/ask candles)
- Instruments: EURUSD, GBPUSD, USDJPY, XAUUSD, USOIL, US30
- Timeframe: H4; total bars: 38818; actual range: 2022-12-01T00:00:00Z ~ 2026-12-16T04:00:00Z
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
| 1 | breakout_donchian | donchian_100_40 | entry=100, exit=40 | 0.14 | -0.32 | 0.13 | 0.9% | -10.1% | 3/6 | 6.5 |
| 2 | breakout_donchian | donchian_100_40 | entry=100, exit=40 | 0.19 | 0.13 | -1.30 | -5.6% | -12.7% | 2/6 | 7.2 |
| 3 | breakout_donchian | donchian_100_10 | entry=100, exit=10 | 0.07 | -0.85 | -0.57 | -1.9% | -11.9% | 1/6 | 9.5 |
| 4 | breakout_donchian | — | — | — | — | — | — | — | — | — |
| 1 | meanrev_bollinger | bollinger_20_1.5_0.0 | entry_z=1.5, exit_z=0.0, window=20 | 0.51 | -0.73 | -0.30 | -0.9% | -11.3% | 2/6 | 39.0 |
| 2 | meanrev_bollinger | bollinger_100_2.5_0.5 | entry_z=2.5, exit_z=0.5, window=100 | 0.33 | 0.20 | 1.11 | 5.0% | -9.1% | 5/6 | 6.0 |
| 3 | meanrev_bollinger | bollinger_100_2.5_0.5 | entry_z=2.5, exit_z=0.5, window=100 | 0.17 | 1.11 | 0.23 | -2.3% | -15.2% | 3/6 | 5.2 |
| 4 | meanrev_bollinger | bollinger_100_2.5_0.0 | entry_z=2.5, exit_z=0.0, window=100 | 0.28 | 0.55 | -0.22 | -4.0% | -9.5% | 3/6 | 6.0 |
| 1 | meanrev_rsi | rsi_21_30_80 | high=80.0, low=30.0, period=21 | 0.53 | -0.00 | 1.33 | 2.3% | -4.6% | 5/6 | 3.3 |
| 2 | meanrev_rsi | rsi_21_30_80 | high=80.0, low=30.0, period=21 | 0.28 | 1.33 | 1.10 | 3.0% | -2.1% | 4/6 | 2.2 |
| 3 | meanrev_rsi | rsi_21_30_80 | high=80.0, low=30.0, period=21 | 0.50 | 1.10 | 0.86 | 4.9% | -4.1% | 5/6 | 1.8 |
| 4 | meanrev_rsi | rsi_21_30_80 | high=80.0, low=30.0, period=21 | 0.67 | 0.86 | -0.59 | -2.0% | -7.0% | 1/6 | 3.3 |
| 1 | momentum_ts | momentum_48_0 | lookback=48, threshold_bps=0 | 0.01 | 0.38 | 0.39 | 2.5% | -10.8% | 3/6 | 46.0 |
| 2 | momentum_ts | momentum_48_0 | lookback=48, threshold_bps=0 | 0.24 | 0.39 | -1.42 | -5.0% | -14.1% | 2/6 | 57.0 |
| 3 | momentum_ts | momentum_480_0 | lookback=480, threshold_bps=0 | 0.35 | 0.35 | -0.95 | 1.0% | -16.2% | 1/6 | 20.7 |
| 4 | momentum_ts | momentum_240_25 | lookback=240, threshold_bps=25 | 0.64 | -0.46 | 0.32 | 3.5% | -12.2% | 3/6 | 9.0 |
| 1 | trend_sma | sma_50_200 | fast=50, slow=200 | 0.29 | 0.15 | 0.23 | -2.1% | -12.8% | 3/6 | 5.5 |
| 2 | trend_sma | sma_50_200 | fast=50, slow=200 | 0.56 | 0.23 | 0.05 | -1.1% | -11.9% | 3/6 | 7.2 |
| 3 | trend_sma | sma_50_200 | fast=50, slow=200 | 0.42 | 0.05 | -0.19 | 1.5% | -14.7% | 3/6 | 6.0 |
| 4 | trend_sma | sma_50_200 | fast=50, slow=200 | 0.19 | -0.19 | 0.65 | 3.8% | -10.6% | 3/6 | 4.5 |

## Family stability across folds

| Family | Folds selected | Positive validation folds | Positive test folds | Mean test Sharpe | Median test Sharpe | Mean test return | Mean test max drawdown | Mean positive symbols | Selection counts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| breakout_donchian | 3/4 | 1/3 | 1/3 | -0.58 | -0.57 | -2.2% | -11.6% | 33.3% | donchian_100_10 x1, donchian_100_40 x2 |
| meanrev_bollinger | 4/4 | 3/4 | 1/4 | 0.21 | 0.01 | -0.5% | -11.2% | 54.2% | bollinger_100_2.5_0.0 x1, bollinger_100_2.5_0.5 x2, bollinger_20_1.5_0.0 x1 |
| meanrev_rsi | 4/4 | 3/4 | 3/4 | 0.67 | 0.98 | 2.1% | -4.5% | 62.5% | rsi_21_30_80 x4 |
| momentum_ts | 4/4 | 3/4 | 3/4 | -0.42 | -0.32 | 0.5% | -13.3% | 37.5% | momentum_240_25 x1, momentum_480_0 x1, momentum_48_0 x2 |
| trend_sma | 4/4 | 3/4 | 2/4 | 0.18 | 0.14 | 0.5% | -12.5% | 50.0% | sma_50_200 x4 |

## Fixed reference strategy: trend_sma/sma_50_200

The reference is evaluated on every fold's test window without reselecting parameters so its stability can be compared with the per-fold selection rule.

| Fold | Train Sharpe | Val Sharpe | Test Sharpe | Test mean return | Test max drawdown | Test positive symbols | Test trades |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.29 | 0.15 | 0.23 | -2.1% | -12.8% | 3/6 | 5.5 |
| 2 | 0.56 | 0.23 | 0.05 | -1.1% | -11.9% | 3/6 | 7.2 |
| 3 | 0.42 | 0.05 | -0.19 | 1.5% | -14.7% | 3/6 | 6.0 |
| 4 | 0.19 | -0.19 | 0.65 | 3.8% | -10.6% | 3/6 | 4.5 |

Reference summary: mean test Sharpe 0.18, positive test folds 2/4, mean test return 0.5%, mean test max drawdown -12.5%, mean positive symbols 50.0%.

## Buy-and-hold benchmark

| Fold | Test Sharpe | Test mean return | Test max drawdown | Test positive symbols |
|---|---:|---:|---:|---:|
| 1 | 0.65 | 2.6% | -13.3% | 3/6 |
| 2 | 1.13 | 7.6% | -8.8% | 4/6 |
| 3 | 0.72 | 11.3% | -12.8% | 6/6 |
| 4 | -0.85 | -6.2% | -14.1% | 1/6 |

Benchmark summary: mean test Sharpe 0.41, positive test folds 3/4, mean test return 3.8%, mean test max drawdown -12.2%.

## Interpretation and risk boundaries

- The rolling selection result is the actual deployable research estimate: parameters are chosen only from data available before each test window.
- Parameters may change across folds; selection counts show how often each parameter set wins. A family with a positive mean across folds but unstable selection is weaker evidence than a consistently selected parameter set.
- Fold windows partially reuse earlier data for later training windows; test windows are non-overlapping only when the step is at least the test length. Results are still subject to multiple testing across candidates, families, and instruments.
- The backtest does not model overnight swap, commission, slippage, gaps, volatility-based position sizing, or portfolio correlation/drawdown limits. Treat these results as research signals, not a promise of returns or a basis for live trading.
