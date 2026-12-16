# SmartTrader Quantitative Strategy Research Report

## Data and backtest conventions

- Data source: Exness Trader API v1.0.2 (read-only bid/ask candles)
- Instruments: EURUSD, GBPUSD, USDJPY, XAUUSD, USOIL, US30
- Timeframe: H4; total bars: 38818; actual range: 2022-12-01T00:00:00Z ~ 2026-12-16T04:00:00Z
- Train: [2022-12-01T00:00:00Z, 2024-12-01T00:00:00Z)
- Validation: [2024-12-01T00:00:00Z, 2025-12-01T00:00:00Z)
- Test: [2025-12-01T00:00:00Z, 2026-12-16T09:00:00Z)
- Execution: signals are computed from the close price and filled at the next bar's open; there is no lookahead.
- Costs: uses the bid/ask spread at the bar open; a change in position pays half the spread per unit of position change; commission, overnight swap, slippage, and liquidity impact are not modeled.
- Annualization: Sharpe and volatility use 252 trading periods per year; returns are equal-weighted averages across instruments, not a portfolio equity curve.

Bars per instrument: EURUSD=6504, GBPUSD=6504, USDJPY=6504, XAUUSD=6459, USOIL=6457, US30=6390

## Candidate strategies and selection rule

Candidate families: SMA trend crossover, Donchian channel breakout, Bollinger mean reversion, RSI mean reversion, and time-series momentum.
Within each family, candidates are ranked on the training set by cross-instrument mean Sharpe and the top 3 form the shortlist; on the validation set (using only candidates shortlisted during training) one candidate is chosen by mean Sharpe; the test set is used only for final out-of-sample evaluation and never for tuning.

## Best candidate per family

| Family | Strategy | Params | Train Sharpe | Val Sharpe | Test Sharpe | Test mean return | Test max drawdown | Test positive symbols | Test trades |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend_sma | sma_50_200 | fast=50, slow=200 | 0.28 | 0.15 | 0.37 | 8.1% | -16.6% | 5/6 | 9.5 |
| breakout_donchian | donchian_100_40 | entry=100, exit=40 | 0.04 | -0.39 | 0.19 | 3.5% | -16.5% | 3/6 | 12.7 |
| meanrev_bollinger | bollinger_100_2.5_0.5 | entry_z=2.5, exit_z=0.5, window=100 | 0.27 | 0.48 | -0.04 | -5.5% | -16.4% | 3/6 | 11.0 |
| meanrev_rsi | rsi_21_30_80 | high=80.0, low=30.0, period=21 | 0.32 | 1.20 | -0.04 | 2.0% | -7.8% | 3/6 | 5.8 |
| momentum_ts | momentum_48_10 | lookback=48, threshold_bps=10 | 0.07 | -0.32 | -0.40 | -5.1% | -22.7% | 1/6 | 75.5 |
| Benchmark | buy_and_hold | — | 0.59 | 0.84 | -0.12 | 1.5% | -19.2% | 3/6 | 1.0 |

## Out-of-sample detail for selected strategies (test set)

### trend_sma / sma_50_200

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | 2.4% | 0.40 | -5.1% | 44.4% | 9 | 100.0% |
| GBPUSD | 1.7% | 0.27 | -5.1% | 36.4% | 11 | 100.0% |
| USDJPY | -5.5% | -0.68 | -11.0% | 38.5% | 13 | 100.0% |
| XAUUSD | 30.2% | 1.01 | -22.9% | 66.7% | 6 | 100.0% |
| USOIL | 7.6% | 0.40 | -46.9% | 44.4% | 9 | 100.0% |
| US30 | 12.4% | 0.82 | -8.2% | 55.6% | 9 | 100.0% |

### breakout_donchian / donchian_100_40

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | 6.8% | 1.25 | -3.7% | 60.0% | 10 | 68.4% |
| GBPUSD | 0.9% | 0.18 | -6.1% | 42.9% | 14 | 73.1% |
| USDJPY | -7.3% | -1.26 | -9.2% | 28.6% | 14 | 48.7% |
| XAUUSD | 27.9% | 1.09 | -21.4% | 75.0% | 8 | 68.3% |
| USOIL | -3.6% | 0.16 | -46.9% | 46.7% | 15 | 63.8% |
| US30 | -3.9% | -0.26 | -11.5% | 46.7% | 15 | 65.2% |

### meanrev_bollinger / bollinger_100_2.5_0.5

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | -6.8% | -1.33 | -8.0% | 40.0% | 10 | 71.2% |
| GBPUSD | 1.0% | 0.23 | -3.7% | 54.5% | 11 | 49.0% |
| USDJPY | 8.7% | 1.41 | -3.8% | 81.8% | 11 | 44.5% |
| XAUUSD | -12.4% | -0.42 | -25.4% | 37.5% | 8 | 60.7% |
| USOIL | -26.3% | -0.38 | -47.3% | 41.7% | 12 | 58.9% |
| US30 | 2.7% | 0.27 | -10.3% | 64.3% | 14 | 63.2% |

### meanrev_rsi / rsi_21_30_80

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | -1.6% | -0.57 | -3.3% | 60.0% | 5 | 15.8% |
| GBPUSD | -0.9% | -0.40 | -2.2% | 57.1% | 7 | 13.9% |
| USDJPY | -2.4% | -0.67 | -4.0% | 25.0% | 4 | 10.3% |
| XAUUSD | 8.1% | 0.53 | -13.5% | 77.8% | 9 | 13.7% |
| USOIL | 6.3% | 0.36 | -18.0% | 40.0% | 5 | 14.2% |
| US30 | 2.6% | 0.52 | -5.3% | 40.0% | 5 | 6.7% |

### momentum_ts / momentum_48_10

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | -1.5% | -0.22 | -10.0% | 37.5% | 48 | 100.0% |
| GBPUSD | -1.7% | -0.22 | -8.6% | 35.7% | 56 | 100.0% |
| USDJPY | -12.8% | -1.70 | -14.1% | 26.1% | 69 | 100.0% |
| XAUUSD | -18.8% | -0.55 | -40.2% | 30.1% | 103 | 100.0% |
| USOIL | 7.0% | 0.39 | -51.8% | 37.3% | 83 | 100.0% |
| US30 | -2.7% | -0.10 | -11.5% | 31.9% | 94 | 100.0% |

## Interpretation and risk boundaries

- The train/validation/test split reflects time-extrapolation ability under fixed parameters; within a family only the validation set compares candidates and the test set does not take part in selection, but comparing many strategies, parameters, and instruments at once still introduces multiple-testing bias.
- Evaluation currently covers single instruments with a fixed 1x notional position and does not model volatility-dependent spreads, overnight swap, slippage, gaps, broker matching, or real capital constraints; promising results must be validated forward on a demo account or with small capital.
- Available H1+ history, market hours, and weekend gaps affect the metrics; crypto instruments trade on different schedules from FX/indices/commodities, so applying the same annualization factor is only an approximation.
- The conclusions in this report are research signals, not a promise of returns; any candidate needs a longer out-of-sample window, rolling retraining, and cost-sensitivity analysis before live trading.
