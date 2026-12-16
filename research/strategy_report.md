# SmartTrader Quantitative Strategy Research Report

## Data and backtest conventions

- Data source: Exness Trader API v1.0.2 (read-only bid/ask candles)
- Instruments: EURUSD, GBPUSD, USDJPY, XAUUSD, USOIL, US30
- Timeframe: H1; total bars: 146832; actual range: 2022-12-01T00:00:00Z ~ 2026-12-16T08:00:00Z
- Train: [2022-12-01T00:00:00Z, 2024-12-01T00:00:00Z)
- Validation: [2024-12-01T00:00:00Z, 2025-12-01T00:00:00Z)
- Test: [2025-12-01T00:00:00Z, 2026-12-16T09:00:00Z)
- Execution: signals are computed from the close price and filled at the next bar's open; there is no lookahead.
- Costs: uses the bid/ask spread at the bar open; a change in position pays half the spread per unit of position change; commission, overnight swap, slippage, and liquidity impact are not modeled.
- Annualization: Sharpe and volatility use 252 trading periods per year; returns are equal-weighted averages across instruments, not a portfolio equity curve.

Bars per instrument: EURUSD=25156, GBPUSD=25156, USDJPY=25156, XAUUSD=23882, USOIL=23863, US30=23619

## Candidate strategies and selection rule

Candidate families: SMA trend crossover, Donchian channel breakout, Bollinger mean reversion, RSI mean reversion, and time-series momentum.
Within each family, candidates are ranked on the training set by cross-instrument mean Sharpe and the top 3 form the shortlist; on the validation set (using only candidates shortlisted during training) one candidate is chosen by mean Sharpe; the test set is used only for final out-of-sample evaluation and never for tuning.

## Best candidate per family

| Family | Strategy | Params | Train Sharpe | Val Sharpe | Test Sharpe | Test mean return | Test max drawdown | Test positive symbols | Test trades |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend_sma | sma_20_200 | fast=20, slow=200 | 0.19 | -0.12 | -0.19 | 5.3% | -20.1% | 3/6 | 56.0 |
| breakout_donchian | — | — | — | — | — | — | — | — | — |
| meanrev_bollinger | bollinger_50_2.5_0.5 | entry_z=2.5, exit_z=0.5, window=50 | 0.47 | -0.22 | 0.17 | -2.7% | -14.3% | 3/6 | 74.0 |
| meanrev_rsi | rsi_21_30_80 | high=80.0, low=30.0, period=21 | 0.35 | 0.42 | 0.09 | 1.8% | -9.8% | 4/6 | 26.3 |
| momentum_ts | momentum_480_25 | lookback=480, threshold_bps=25 | 0.03 | 0.20 | 0.29 | 6.1% | -18.7% | 5/6 | 45.0 |
| Benchmark | buy_and_hold | — | 0.60 | 0.84 | -0.13 | 1.4% | -19.4% | 3/6 | 1.0 |

## Out-of-sample detail for selected strategies (test set)

### trend_sma / sma_20_200

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | 1.5% | 0.27 | -6.3% | 29.0% | 62 | 100.0% |
| GBPUSD | -4.5% | -0.66 | -8.4% | 28.8% | 66 | 100.0% |
| USDJPY | -8.1% | -1.04 | -12.5% | 23.3% | 60 | 100.0% |
| XAUUSD | 2.5% | 0.23 | -27.8% | 28.0% | 50 | 100.0% |
| USOIL | 53.7% | 1.01 | -44.6% | 39.5% | 38 | 100.0% |
| US30 | -13.6% | -0.93 | -21.1% | 20.0% | 60 | 100.0% |

### meanrev_bollinger / bollinger_50_2.5_0.5

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | 0.9% | 0.22 | -3.0% | 65.1% | 83 | 55.8% |
| GBPUSD | -0.1% | -0.00 | -3.0% | 59.5% | 74 | 51.5% |
| USDJPY | 0.1% | 0.05 | -7.4% | 69.7% | 76 | 49.2% |
| XAUUSD | -2.8% | -0.01 | -19.9% | 65.7% | 70 | 53.6% |
| USOIL | -28.0% | -0.49 | -42.7% | 56.5% | 69 | 58.9% |
| US30 | 13.7% | 1.26 | -9.9% | 75.0% | 72 | 47.6% |

### meanrev_rsi / rsi_21_30_80

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | 0.6% | 0.23 | -2.4% | 67.7% | 31 | 18.6% |
| GBPUSD | -0.6% | -0.21 | -2.1% | 67.9% | 28 | 17.0% |
| USDJPY | -3.3% | -0.77 | -5.9% | 66.7% | 24 | 14.5% |
| XAUUSD | 3.5% | 0.29 | -14.0% | 66.7% | 27 | 14.9% |
| USOIL | 6.3% | 0.36 | -25.9% | 71.4% | 21 | 10.8% |
| US30 | 4.1% | 0.62 | -8.7% | 74.1% | 27 | 14.2% |

### momentum_ts / momentum_480_25

| Instrument | Test return | Test Sharpe | Max drawdown | Win rate | Trades | Exposure |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD | 7.8% | 1.26 | -3.6% | 43.8% | 16 | 100.0% |
| GBPUSD | 3.5% | 0.56 | -3.9% | 45.0% | 20 | 100.0% |
| USDJPY | -11.4% | -1.53 | -14.0% | 23.1% | 39 | 100.0% |
| XAUUSD | 5.7% | 0.33 | -33.2% | 25.9% | 54 | 100.0% |
| USOIL | 25.0% | 0.67 | -47.6% | 30.7% | 101 | 100.0% |
| US30 | 6.0% | 0.47 | -9.7% | 22.5% | 40 | 100.0% |

## Interpretation and risk boundaries

- The train/validation/test split reflects time-extrapolation ability under fixed parameters; within a family only the validation set compares candidates and the test set does not take part in selection, but comparing many strategies, parameters, and instruments at once still introduces multiple-testing bias.
- Evaluation currently covers single instruments with a fixed 1x notional position and does not model volatility-dependent spreads, overnight swap, slippage, gaps, broker matching, or real capital constraints; promising results must be validated forward on a demo account or with small capital.
- Available H1+ history, market hours, and weekend gaps affect the metrics; crypto instruments trade on different schedules from FX/indices/commodities, so applying the same annualization factor is only an approximation.
- The conclusions in this report are research signals, not a promise of returns; any candidate needs a longer out-of-sample window, rolling retraining, and cost-sensitivity analysis before live trading.
