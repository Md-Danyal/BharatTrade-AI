# WAIT diagnosis

## Snapshot

Read-only inspection on 22 December 2026 around 10:46 IST. The current service.scan() returned NO TRADE with reason “No fresh subscribed feed” for all five symbols. The dashboard can retain a previous scan in session state until Refresh scanner is pressed. The earlier WAIT display was not captured, so its exact historical cause cannot be reconstructed from the present snapshot.

All feed_state rows had subscribed=0. Last observed ticks were around 10:41:56–10:41:57 IST. Each symbol had 19 live one-minute rows, latest starting 10:40 IST. The newest stored candle had good flags but was stale at inspection. A few earlier rows were partial. A good flag does not mean the feed is current.

| Stock | Data status | Strategy status | Validation status | WAIT reason / current result | Required action |
|---|---|---|---|---|---|
| SBIN | 3,000 FYERS 1m and 450 5m historical rows; 19 live rows, feed stopped | Scan stops before evaluation. Last stored analysis had strong bearish regime and no raw condition match | EMA trend 1m and 5m each have zero OOS trades; other stored runs also insufficient | Current NO TRADE from inactive feed. Earlier WAIT cannot be attributed exactly | Verify feed during a user-approved collection session; review evidence and costs |
| RELIANCE | 0 FYERS 1m, 450 5m; 19 live rows, feed stopped | Only 18 usable 1m analysis rows after partial filtering, below 60 | No matching stored evaluation | Current NO TRADE from inactive feed; warm-up and evidence also missing | Obtain authorized 1m history and verify fresh collection |
| HDFCBANK | 0 FYERS 1m, 450 5m; 19 live rows, feed stopped | 18 usable rows, insufficient indicators | No matching stored evaluation | Current NO TRADE from inactive feed; warm-up and evidence also missing | Obtain authorized 1m history and verify fresh collection |
| ICICIBANK | 0 FYERS 1m, 450 5m; 19 live rows, feed stopped | 18 usable rows, insufficient indicators | No matching stored evaluation | Current NO TRADE from inactive feed; warm-up and evidence also missing | Obtain authorized 1m history and verify fresh collection |
| INFY | 0 FYERS 1m, 450 5m; 19 live rows, feed stopped | 17 usable rows, insufficient indicators | No matching stored evaluation | Current NO TRADE from inactive feed; warm-up and evidence also missing | Obtain authorized 1m history and verify fresh collection |

Historical counts above reflect candles() session filtering. Raw SBIN 1m count was 3,060 and raw 5m counts were 462 per symbol. The legacy WebSocket rows in intraday_bars are excluded. Four symbols have only legacy 1m rows in that table. Separate 5m history does not automatically warm the default 1m scan.

## Trace

1. collector.py accepts valid ticks and updates feed_state on its heartbeat. Disconnection sets subscribed to zero. The stored quality events show connected and disconnected.
2. live.py stores minute bars with partial, gap and volume reliability flags. market.py reads the live table and optionally prepends earlier same-resolution FYERS history when live rows are fewer than 100. It removes partial and gap rows. Freshness uses the latest bar end and a 120-second window for 1m.
3. features.py calculates indicators. Without enough rows, EMA50 and other values may be unavailable. Volume-dependent rules also require reliable volume. The last observed 1m volume_reliable flag was false for SBIN, RELIANCE, ICICIBANK and INFY, true for HDFCBANK. Relative volume requires a reliable 21-row window.
4. strategies.py checks conditions, regime, liquidity, risk sizing and net reward/risk. service.scan() stops before this stage when no fresh subscribed feed exists. A no-setup WAIT requires fresh good data and an open market.
5. A candidate must match a positive overall and directional backtest for the exact symbol, resolution, strategy and current risk/cost/filter fingerprint. A missing or insufficient report leaves the candidate WAIT. Risk rejection produces NO TRADE. No report in the snapshot passed the evidence gate.

## Why SBIN EMA had zero trades

All 15 stored backtest runs belonged to SBIN and reported zero out-of-sample trades. The EMA-trend runs at 1m and 5m have neither directional evidence nor a measurable daily lower bound.

A separate read-only screening examined the second half of available SBIN historical rows using full-history causal indicators and default stored settings. It found 470 raw EMA matches at 1m and 96 at 5m. After regime and liquidity checks, 394 and 73 remained. All failed the net reward/risk gate. The observed net ratio ranges were −0.375 to 0.734 at 1m and 0.607 to 1.044 at 5m, below the configured 1.5 minimum. These are screening counts, not exact fold trade counts. Walk-forward uses separate warm-up windows and execution checks. The screen identifies a concrete barrier under current settings, not a reconstruction of each historical run.

No evidence establishes that costs are wrong or that changing them would create an edge. Review estimates against actual charges and observed execution conditions. Keep the thresholds unchanged. More data can establish whether opportunities exist, but cannot guarantee positive results.

## Other findings

- The scanner's generic “No eligible setup” hides the individual rejection gate. A diagnostic breakdown would improve observability.
- Paper entry can accept a WAIT candidate because the route and dashboard do not check action. This is a control gap. No paper position was created in this review.
- The report's claim of successful WebSocket connectivity does not establish fresh complete candles now. A live session was not started here.
- Market status is a weekday estimate without an override. Check the exchange calendar before collection.
