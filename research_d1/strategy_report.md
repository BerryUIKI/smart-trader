# SmartTrader Quantitative Strategy Research Report

## Data and backtest conventions

- Data source: Exness Trader API v1.0.2 (read-only bid/ask candles)
- Instruments: EURUSD, GBPUSD, USDJPY, XAUUSD, USOIL, US30
- Timeframe: D1; total bars: 7562; actual range: 2022-12-01T00:00:00Z ~ 2026-12-15T00:00:00Z
- Train: [2022-12-01T00:00:00Z, 2024-12-01T00:00:00Z)
- Validation: [2024-12-01T00:00:00Z, 2025-12-01T00:00:00Z)
- Test: [2025-12-01T00:00:00Z, 2026-12-16T09:00:00Z)
- Execution: signals are computed from the close price and filled at the next bar's open; there is no lookahead.
- Costs: uses the bid/ask spread at the bar open; a change in position pays half the spread per unit of position change; commission, overnight swap, slippage, and liquidity impact are not modeled.
- Annualization: Sharpe and volatility use 252 trading periods per year; returns are equal-weighted averages across instruments, not a portfolio equity curve.

Bars per instrument: EURUSD=1263, GBPUSD=1263, USDJPY=1263, XAUUSD=1257, USOIL=1257, US30=1259

## Candidate strategies and selection rule

Candidate families: SMA trend crossover, Donchian channel breakout, Bollinger mean reversion, RSI mean reversion, and time-series momentum.
Within each family, candidates are ranked on the training set by cross-instrument mean Sharpe and the top 3 form the shortlist; on the validation set (using only candidates shortlisted during training) one candidate is chosen by mean Sharpe; the test set is used only for final out-of-sample evaluation and never for tuning.

## Best candidate per family

| Family | Strategy | Params | Train Sharpe | Val Sharpe | Test Sharpe | Test mean return | Test max drawdown | Test positive symbols | Test trades |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend_sma | sma_20_100 | fast=20, slow=100 | 0.06 | 0.64 | -0.03 | 2.0% | -18.1% | 3/6 | 5.3 |
| breakout_donchian | donchian_20_10 | entry=20, exit=10 | 0.02 | -0.21 | 0.27 | 9.8% | -12.1% | 3/6 | 8.7 |
| meanrev_bollinger | bollinger_20_2.5_0.5 | entry_z=2.5, exit_z=0.5, window=20 | 0.52 | 0.24 | 0.35 | 1.5% | -12.4% | 3/6 | 7.8 |
| meanrev_rsi | rsi_14_25_75 | high=75.0, low=25.0, period=14 | 0.63 | 0.70 | 0.48 | -0.6% | -9.3% | 4/6 | 2.7 |
| momentum_ts | momentum_480_25 | lookback=480, threshold_bps=25 | 0.36 | 0.36 | -0.03 | -7.3% | -18.0% | 2/6 | 3.5 |
| Benchmark | buy_and_hold | — | 0.51 | 0.73 | -0.10 | 1.4% | -18.0% | 2/6 | 1.0 |

## Out-of-sample detail for selected strategies (test set)

### trend_sma / sma_20_100

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | -3.0% | -0.43 | -9.2% | 14.3% | 7 | 100.0% |
| GBPUSD | -3.6% | -0.46 | -8.9% | 14.3% | 7 | 100.0% |
| USDJPY | -3.6% | -0.39 | -8.2% | 40.0% | 5 | 100.0% |
| XAUUSD | 11.5% | 0.45 | -25.4% | 75.0% | 4 | 100.0% |
| USOIL | 6.7% | 0.35 | -43.9% | 40.0% | 5 | 100.0% |
| US30 | 3.7% | 0.28 | -13.1% | 50.0% | 4 | 100.0% |

### breakout_donchian / donchian_20_10

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | 6.7% | 1.07 | -2.8% | 62.5% | 8 | 88.3% |
| GBPUSD | -2.4% | -0.34 | -6.6% | 45.5% | 11 | 79.4% |
| USDJPY | -2.9% | -0.36 | -6.8% | 28.6% | 7 | 74.8% |
| XAUUSD | 7.5% | 0.35 | -20.2% | 57.1% | 7 | 71.4% |
| USOIL | 51.0% | 0.93 | -23.4% | 44.4% | 9 | 70.8% |
| US30 | -1.0% | -0.01 | -12.5% | 40.0% | 10 | 72.1% |

### meanrev_bollinger / bollinger_20_2.5_0.5

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | -6.3% | -1.22 | -7.2% | 42.9% | 7 | 64.1% |
| GBPUSD | -0.3% | -0.05 | -2.2% | 50.0% | 6 | 41.4% |
| USDJPY | 9.3% | 1.64 | -2.1% | 88.9% | 9 | 50.6% |
| XAUUSD | 21.5% | 0.87 | -13.4% | 71.4% | 7 | 44.3% |
| USOIL | -30.1% | -0.44 | -43.3% | 40.0% | 10 | 59.7% |
| US30 | 14.6% | 1.30 | -6.0% | 75.0% | 8 | 38.3% |

### meanrev_rsi / rsi_14_25_75

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | 0.4% | 0.14 | -2.9% | 50.0% | 4 | 24.8% |
| GBPUSD | 2.7% | 1.30 | -0.5% | 100.0% | 2 | 8.6% |
| USDJPY | 5.3% | 1.37 | -1.5% | 100.0% | 4 | 23.9% |
| XAUUSD | 6.5% | 0.39 | -14.1% | 100.0% | 4 | 20.9% |
| USOIL | -18.6% | -0.30 | -36.8% | 50.0% | 2 | 12.0% |
| US30 | 0.0% | 0.00 | 0.0% | 0.0% | 0 | 0.0% |

### momentum_ts / momentum_480_25

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | 0.8% | 0.15 | -7.2% | 50.0% | 2 | 100.0% |
| GBPUSD | 1.0% | 0.16 | -8.2% | 16.7% | 6 | 100.0% |
| USDJPY | -0.1% | 0.02 | -6.4% | 20.0% | 5 | 100.0% |
| XAUUSD | -12.5% | -0.25 | -35.8% | 0.0% | 1 | 100.0% |
| USOIL | -33.0% | -0.35 | -37.9% | 16.7% | 6 | 100.0% |
| US30 | -0.1% | 0.06 | -12.5% | 0.0% | 1 | 100.0% |

## Interpretation and risk boundaries

- The train/validation/test split reflects time-extrapolation ability under fixed parameters; within a family only the validation set compares candidates and the test set does not take part in selection, but comparing many strategies, parameters, and instruments at once still introduces multiple-testing bias.
- Evaluation currently covers single instruments with a fixed 1x notional position and does not model volatility-dependent spreads, overnight swap, slippage, gaps, broker matching, or real capital constraints; promising results must be validated forward on a demo account or with small capital.
- Available H1+ history, market hours, and weekend gaps affect the metrics; crypto instruments trade on different schedules from FX/indices/commodities, so applying the same annualization factor is only an approximation.
- The conclusions in this report are research signals, not a promise of returns; any candidate needs a longer out-of-sample window, rolling retraining, and cost-sensitivity analysis before live trading.
