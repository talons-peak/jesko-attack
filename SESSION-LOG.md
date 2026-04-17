# Jesko Attack — Session Log

## Current Version: Breakout Bracket (entry=2.5, TP=2.5, SL=3.0)

### 2026-04-17: Jesko Attack Created

Standalone Breakout Bracket bot created in `C:\Users\talon\trading\jesko-attack\`
- Stripped all old scoring system, filters, shadow trackers
- Clean engine with just bracket logic + tick data collection
- Fixed exit price bug (was counting full gap instead of capping at TP/SL)
- NT indicator updated, demo account set to DEMO5932076
- BB2 saved separately in `C:\Users\talon\trading\BB2\`

**Config:** Entry=2.5pts, TP=2.5pts, SL=3.0pts, Max hold=60s, 10 contracts MNQ

**Monday Plan:**
1. Sunday 4PM MT: Start paper mode, verify data flows
2. Monday: Demo account testing
3. Tuesday: Live with 5 contracts if demo checks out

---

### 2026-04-17: BB Overnight Results (from old scalper engine)

**Overnight run (~8 hours, Asia + London + early US):**

| Bot | Trades | WR | Profit |
|---|---|---|---|
| BB2 (TP=1.5, open+30s) | 424W/115L/83TE | 79% | +$10,250 |
| BB (TP=2.5) | 184W/54L/86TE | 77% | +$8,625 |
| Original (Day 1 settings) | 56W/6L/9TE | 90% | +$125 |
| Main bot (current) | 46W/14L/2TE | 77% | -$320 |

**Key takeaway:** BB2 with tighter TP and double entries is the clear winner. Main scoring bot is losing money. Original bot barely breaks even.

---

### 2026-04-16: Breakout Bracket + Bug Fixes

**Changes Made:**
- Built Breakout Bracket (BB) — direction-neutral, entry=2.5pts from candle open, TP=2.5, SL=3.0
- Built BB2 — same but TP=1.5, takes trades at candle open AND 30s mark
- Built Original Bot shadow copy (Day 1 settings) to compare against current
- Removed MES filter (was blocking 34 winners to save 4 losses — net -$575)
- Removed time filter — now just tags session instead of blocking
- Converted MES agreement to tag instead of filter
- Fixed restart bug in strategy lab and BB (was trading on old candle history)
- Fixed skipped file not writing on new days
- Added 3-tier scale out to strategy lab (50%@2, 25%@3, 25%@4)
- Found and reported bad shadow tracking numbers — strategy lab inflated by restart bug

**BB live results (74 min run):** 15W/5L/23TE (75% WR) — +$290 — verified trade by trade
**BB2 live results (30 min run):** 11W/1L/8TE (92% WR) — +$275

**Lessons learned:**
- MES filter helped on Day 2 data but hurt on Day 3 — too aggressive as a hard block
- Every "improvement" to the scoring system reduced trade volume without fixing the core TP/SL ratio problem
- The scoring system with TP=2/SL=8-12 is fundamentally flawed — wins too small vs losses
- Bracket orders don't need to predict direction — just need movement
- Must verify backtest numbers before reporting them

---

### 2026-04-15: Major Improvements Day

**Changes Made:**
- Shadow TP/SL tracker — tests 80 combos (TP 1-8, SL 2-12) on every entry
- Time filter — only trades Asia (5PM-12AM MT) + US Morning (6AM-12PM MT)
- Score cap — skips score 10+ (data showed 67% WR vs 80-83% for 7-9)
- MES SMT confirmation — checks if MES is moving same direction over last 10s
- Time exit (TE) now tracked separately from wins/losses
- Strategy Lab (`strategy_lab.py`) — shadow-tracks 3 experimental strategies:
  - Dynamic SL (candle-low stop instead of fixed 8pt)
  - Volume spike + momentum entry (3x avg volume + fast price move)
  - Scale out (half at 2pts, rest at 4pts with BE stop)
- MGC tick data collection added (`nt_bridge_mgc/`)
- Fixed timezone: system clock is Pacific, engine uses mt_now() = +1hr for Mountain Time
- Skipped trades logged to `trades/skipped_*.csv` for verification

**Key Data Findings:**
- MES SMT confirmation: 98% WR when MES agrees, 30% when it disagrees (verified trade-by-trade)
- MNQ leads MES 62% of the time (breaks silence first)
- Time of day: US Morning 83% WR (+$975), Asia 75% (+$500), US Afternoon 61% (-$380)
- Score 10+ actually underperforms score 7-9
- BUY 81% WR vs SELL 74% WR across both days (bullish bias)
- MGC choppiness: 62% (between MNQ 59% and MES 72%)

**Day 2 Results:**
- First session (pre-filters): 24 trades | 16W/8L | 67% WR | -$565 (hit kill switch)
- Full day total: 79 trades | ~67% WR | choppy market hurt performance
- Fixed 8pt SL is the #1 problem — each loss wipes 4 wins

**Tomorrow's Plan:**
- Bracket order strategy implementation
- Collect more MGC data to compare with MNQ
- First full day with all filters (time + score cap + MES SMT) active
- Strategy lab collects data on dynamic SL, volume spike, scale out

---

### 2026-04-14: Config Updates + MES Monitoring

**Changes Made:**
- SL changed from 12pts to 8pts ($160 per loss instead of $240)
- Score threshold raised from 5 to 6 (cuts weak trades that lost $389)
- Removed EMA from scoring (9 factors now, was not filtering anything useful)
- Added tick data recording (every price change with millisecond timestamps)
- Added MES data collection via second NT bridge (`nt_bridge_mes/`)
- Tick data now saves to `tick_data/ticks_MNQ_*.csv` and `tick_data/ticks_MES_*.csv`

**Current Config:**
- Mode: paper | TP: 2pts ($40) | SL: 8pts ($160) | Contracts: 10
- Entry score threshold: 6 (9 factors scored)
- Max hold: 5 min | Cooldown: 60s | Kill switch: $500

**Scoring Factors (9):**
streak, body_size, body_growth, close_strength, volume, vol_trend,
not_overextended, room_to_run, volatility

**Day 1 Results (2026-04-14):**
- 138 trades | 112W/26L | 81% WR
- Gross: +$1,090 | Commissions: -$966 | Net: +$124
- Commissions eating 89% of profit — major problem
- Score 5 trades lost $389, score 6-8 was the sweet spot (82-85% WR)

**Commission Analysis:**
- MNQ: 10 contracts × $0.35 × 2 sides = $7/trade (17.5% of a $40 win)
- NQ: 1 contract × $1.38 × 2 = $2.76/trade (6.9%) — needs $1,000 margin
- MES: 4 contracts × $0.35 × 2 = $2.80/trade (7.0%) — needs $50 margin
- MGC: 2 contracts × $0.70 × 2 = $2.80/trade (7.0%) — needs $200 margin

---

## CHANGELOG — Ideas to Implement

### Priority 1: Commissions Fix
- [ ] Switch from MNQ (10 contracts, $7/trade) to MES (4 contracts, $2.80/trade) — same $40 per 2pt win, 60% less commission
- [ ] Or switch to NQ (1 contract, $2.76/trade) when account has $1,000+ margin

### Priority 2: Better Entry Quality
- [x] Score threshold raised to 6 (done 2026-04-14)
- [ ] Bigger TP — 3 or 4 points instead of 2. $80 win with $2.80 commission = 3.5% instead of 17.5%
- [ ] Combine TP increase + threshold increase. Fewer trades, bigger wins. Projected +$1,750/day at 70 trades, 80% WR, 4pt TP on MES

### Priority 3: ICT Integration (Separate Project)
- [ ] Create a separate bot/file dedicated to learning ICT concepts
- [ ] Focus on: ICT 2022 Model and Mentorship content
- [ ] Study Dodgy'sDD content — his picks on which ICT concepts actually work
- [ ] Goal: learn higher timeframe bias (15min/1hr) to filter 1-min scalp direction
- [ ] Keep completely separate from main bot until proven, then merge
- [ ] Do NOT modify the scalper engine to experiment with ICT — use a separate file

### Priority 3.5: Timeframe Testing
- [ ] Test 5-min candles vs 1-min with the same scoring system
- [ ] Use existing tick data to simulate both and compare WR/profit
- [ ] 1-min = more trades + more chop, 5-min = cleaner signals + fewer entries
- [ ] Need data to decide, don't guess

### Priority 4: New Strategies
- [ ] Bracket order strategy — place buy AND sell limit orders X points from candle open, whichever hits first takes TP, cancel the other. Direction-neutral. Need tick data to validate how far candles move from open before reversing
- [ ] Time-of-day filter — only trade high-momentum hours (9:30-11:00 ET open, 3:00-4:00 ET power hour). Skip lunch chop (12:00-2:00 ET)

### Priority 4: Data Collection (in progress)
- [x] Recording tick data for MNQ (every price change with timestamps)
- [x] Recording tick data for MES (same)
- [ ] After a few days of tick data: analyze how far candles move from open in each direction, find sweet spots for bracket order entry/TP distances
- [ ] Compare MNQ vs MES tick behavior — which trends better, which is choppier

### Future Ideas
- [ ] Scale up contracts once strategy is proven (MES 4 → 8 → 12, or move to NQ)
- [ ] Run on multiple markets simultaneously
- [ ] Add chart visualization (draw entry/exit arrows on NT chart)

---

### 2026-04-13: Complete Rebuild
Rebuilt from crypto multi-market to MNQ futures micro-scalping.

**Architecture:** Python bot ← reads files ← NinjaTrader bridge indicator
- NT indicator writes tick + candle data to `nt_bridge/`
- Python bot scores entries, manages trades, logs everything

**Key Files:**
- engine.py — score-based scalper engine
- config.json — MNQ config (point-based TP/SL)
- nt_bridge/MicroScalperBridge.cs — NinjaTrader data bridge indicator
- Installed at: `OneDrive/Documents/NinjaTrader 8/bin/Custom/Indicators/`
- trades/ — trade logs
- records/ — market snapshots on every candle
- tick_data/ — raw tick prices with timestamps (MNQ + MES)

**How to Restart:**
1. Clear bridge data: `echo "timestamp,open,high,low,close,volume" > nt_bridge/candles.csv`
2. In NT: MNQ JUN 26 1-min chart with MicroScalperBridge (path: `nt_bridge`)
3. In NT: MES JUN 26 1-min chart with MicroScalperBridge (path: `nt_bridge_mes`)
4. If indicator missing: NinjaScript Editor, press F5
5. Run `python engine.py` — needs ~20 min warmup

**What We Learned:**
- VWAP/EMA as entry signals don't work
- 1-min candle data can't backtest micro-scalps (need tick data)
- Score 5 trades lose money, score 6-8 is the sweet spot
- Commissions are the #1 problem — MNQ at 10 contracts is 17.5% per win
- MES or NQ have 60% lower commissions for same exposure
- NT indicator MUST use isRealtime flag to skip historical bars

---

## Previous Version: Scalper v2 (Crypto Multi-Market) — DEPRECATED

- v1 started on BTC/USD with VWAP bounce + EMA — lost money
- Added 7 strategies, tested on BTC — all lost money
- Switched to altcoins — found profitability on DOGE, ETH, SOL, LINK, AVAX, XRP
- v3: Pivoted to MNQ futures micro-scalping (current)
