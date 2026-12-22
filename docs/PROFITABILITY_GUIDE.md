# Profitability guide

## What the evidence establishes

1. Software correctness means the code behaves as tested. The 22 synthetic tests passed and 44 files compiled.
2. Data correctness requires independent checks of live and historical prices, volume and timestamps. The earlier report verified a bounded connection, but this review did not start a collector.
3. A valid signal requires fresh completed data, matching rules and risk checks. A setup is a candidate.
4. Historical profitability describes simulated past results after estimated costs.
5. Out-of-sample profitability describes results on later periods withheld from earlier evaluation. It remains vulnerable to selection bias.
6. Forward paper profitability describes prospectively recorded simulated results.
7. Real-world profitability depends on actual fills, costs and market conditions. None of the earlier stages guarantees it.

## Available results

The database snapshot contained 15 backtest runs, all for SBIN. The stored out-of-sample metrics showed zero trades, zero wins and losses, zero net profit and zero recorded costs. Profit factor was null. There were no paper positions or model versions. A zero-trade result provides no estimate of win probability or expectancy. The displayed zero drawdown and zero expectancy are empty-sample defaults, not evidence of safety or break-even performance.

The separate SBIN EMA screening in WAIT_DIAGNOSIS.md found candidates rejected by net reward/risk after estimated costs. The diagnostic is not a new backtest or a realized profit record.

## Reading the metrics

| Metric | Meaning and limitation |
|---|---|
| Trades | Count of completed simulated trades. Count independent days and regimes too. |
| Win rate | Net winning trades divided by all trades. Undefined in practice with no trades, although code returns zero. |
| Average win and loss | Mean positive and negative net P&L respectively. Empty groups return zero. |
| Gross profit | Positive values of net plus explicit fees. Spread and slippage remain in fill prices. |
| Costs | Explicit fees summed across trades. Embedded spread and slippage are not separately reported. |
| Net P&L | Sum of simulated net trade outcomes after fees and adjusted fills. |
| Profit factor | Sum of net wins divided by absolute net losses. Null when no losses exist. |
| Expectancy | Mean net P&L per trade. Zero is a placeholder when there are no trades. |
| Maximum drawdown | Largest drop from a prior peak in cumulative closed-trade net P&L. It excludes intratrade and open-position drawdown. |
| Reward/risk | Setup target reward divided by stop loss after estimated costs. The first target is used for screening. It is not the realized ratio. |
| Strategy and symbol | Backtest rows identify both. Compare matched settings and periods. |
| Regime | Setup carries regime, but the standard metrics do not aggregate by regime. A dedicated breakdown is needed. |

## How validation works

app/research/backtest.py divides the later half of history into three chronological holdout folds, with 60 earlier rows for warm-up. It replays fixed rules and uses next-open entries, a gap check, stop-first intrabar handling, costs and trailing. It forces an exit at the end of data or a missing interval. A data_end exit invalidates positive evidence. The gate uses a daily mean minus 1.96 standard errors, at least 50 trades and 20 traded days, overall and by direction. Dependence and repeated strategy selection can make that bound overconfident.

app/research/models.py uses purged chronological splits, training-only selection and scaling. It evaluates classification metrics, and drift monitoring compares feature distributions. The model is not used to select scanner actions. Its label threshold approximates costs and is not a full execution simulation.

## Reliability checks

- Look-ahead: features use rolling or past values and resistance is shifted. Replay uses next-open execution. Verify with causal tests. Higher-timeframe groups must be complete.
- Leakage: EOD liquidity uses dates strictly before the session. Model splits purge a horizon. Repeated tuning on holdouts would contaminate them.
- Survivorship: the current watchlist and available instruments may omit delisted or illiquid stocks. Historical selection is not a complete point-in-time universe.
- Fills: stop-first handling is conservative when both levels occur within a bar, but OHLC cannot reveal the actual path or liquidity. Data-end exits and idealized prices can distort results.
- Costs: fees, spread and slippage are configurable estimates. Check current schedules and plausible observed spreads. A single fixed slippage assumption is uncertain.
- Candles: live volume can be unreliable. Historical rows are assumed reliable by the reader. Missing rows can affect indicators and exits.
- Overfitting: testing many strategies, symbols or settings increases the chance of accidental winners. Keep a final untouched period and forward records.
- Sample size: trades can cluster on the same day or regime. More independent days and diverse conditions improve confidence. Do not turn the code's minimum gate into a profitability guarantee.

The standard metrics omit separate slippage attribution, regime summaries, portfolio-level marked drawdown and uncertainty adjusted for dependence. Sharpe and Sortino use daily net amounts on traded days only, so interpret them cautiously. See VALIDATION_ROADMAP.md for the next checks.
