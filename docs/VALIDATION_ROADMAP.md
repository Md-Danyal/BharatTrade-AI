# Validation roadmap

No stage establishes future profits. Preserve the existing database and run destructive or state-changing tests only against isolated copies. Configuration changes require review.

## Phase 1 — Software correctness

Tasks: run the existing isolated tests and compile Python in memory. Review scanner, paper entry and dashboard behavior. Add regression tests for rejected paper entries and explicit rejection reasons after approval of a concrete fix.

Tests: synthetic causal indicators, candle separation, risk limits, API health, dashboard pages and paper lifecycle. Existing result 22 passed, one upstream deprecation warning, 44 files compiled.

Pass when tests pass and paper entry enforces the same eligibility and validation as the scanner. Fail if a WAIT or NO TRADE candidate can be entered. Fix the control gap before relying on the paper workflow.

## Phase 2 — Live data correctness

Tasks: with user approval, collect a bounded market-hours sample. Compare observed tick timestamps and completed one-minute bars against permitted provider history. Check five-minute grouping, gaps, partial flags and volume reliability. Confirm holidays and special sessions.

Tests: fresh feed_state, advancing candle times, valid OHLC, reliable coverage and clean shutdown. Compare like-for-like timestamps and sessions. Provider history may differ from tick aggregation.

Pass when observed data meets documented freshness and completeness checks and discrepancies are explained. Fail on unexplained gaps or stale feeds. Repair collection or obtain missing authorized history before proceeding.

## Phase 3 — Strategy and signal correctness

Tasks: verify each rule against known synthetic cases and real completed bars. Record each rejection gate, including liquidity, regime, cost and risk. Check that no future data enters a decision.

Tests: causal feature comparisons, boundary tests, all directions, stale data, insufficient warm-up and risk lockouts. Synthetic cases test logic only.

Pass when expected decisions and reasons match the implementation and validation is enforced. Fix defects without loosening thresholds to generate signals.

## Phase 4 — Historical and out-of-sample validation

Tasks: obtain sufficient authorized history for each symbol and resolution, freeze rules and cost assumptions, run chronological holdouts, inspect fills and compare regimes. Screen for leakage, selection bias and realistic costs.

Tests: report trades and traded days by direction, strategy and symbol, net expectancy, drawdown and sensitivity to costs. Current code requires at least 50 trades and 20 traded days, positive lower daily mean bound and no data_end exits for positive evidence. SBIN's stored runs have zero trades.

Pass the code gate only when its conditions hold, and separately assess independence, market diversity and multiple testing. Fail on insufficient or negative evidence. Keep WAIT when evidence is absent. More observations from one market episode do not provide equivalent independent evidence.

## Phase 5 — Forward paper trading

Tasks: after the entry control gap is resolved, freeze settings, record decisions and simulated fills prospectively, apply valid completed candles and reconcile ledger costs. Review missing data and position updates.

Tests: compare expected and recorded orders, fills, stop handling and open risk. Track rejected signals as well as entered ones.

Pass when the journal reconciles and forward evidence covers varied conditions without unexplained execution differences. Fail on control violations or unreliable data. Do not infer real fills from simulated results.

## Phase 6 — Performance review and future use

Tasks: review net results, drawdown, uncertainty, costs and regime concentration. Compare historical holdouts with forward outcomes. Decide whether to continue research, pause or abandon a strategy.

Tests: review independent trading days, stability across symbols and periods, adverse cost assumptions and operational reliability. Model drift monitoring is separate from scanner decisions.

Pass means evidence is sufficient for the decision being considered, with uncertainty explicitly recorded. No fixed profitability target is proposed. Real trading adds execution and financial risks that paper results cannot resolve. The user alone decides whether to trade.
