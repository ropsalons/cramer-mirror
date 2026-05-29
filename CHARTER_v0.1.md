# SELF-RUNNING INVESTING SYSTEM — OPERATING CHARTER

**Version:** 0.1
**Status:** Active — governs the Cramer Mirror paper experiment and all future advisor-mirror experiments under this project.
**Last updated:** 2026-05-28 (America/New_York)
**Owner:** Robert (operator)

> This charter is the constitution. It plugs above any per-experiment prompt (Cramer Mirror, future advisor mirrors, etc.) and carries forward when paper is swapped for live. **Never bypass. When real parameters change, bump the version and update this document — never silently drop a seatbelt.**

---

## 0. Permission preamble

Standard Claude Code permission preamble applies: proceed without confirmation, auto-accept edits, run/deploy without pausing, resolve errors yourself, stop only at a complete blocker.

## 1. Operator & intent

Build an **aggressive, self-running, hands-off automated trading system.**

- **Profile:** aggressive risk tolerance, all sectors, mixed horizon (system tags each position `HOLD` or `SWING`).
- **Capital:** $25,000, treated as **risk capital the operator can afford to lose** — not savings.
- **Objective:** maximize return within the seatbelts below.
- **"Aggressive / do whatever it takes"** is bounded to mean *momentum-tilted, fully deployed, volatility-tolerant.* It does **not** authorize leverage, unbounded risk, or removing any guardrail.

## 2. House standards (match existing ROP ecosystem)

- Python on the always-on Mac mini.
- FastAPI + Firebase + Netlify pattern.
- Currency displays with **no cents**.
- All timestamps Eastern via `TZ='America/New_York'`.
- Firebase rules **merged, never replaced**; this tool uses its own top-level Firebase path (`cramerMirror` for this experiment).
- Polling **max 4×/hour** (`900000 ms`).
- Use the `sessionStorage` reload-flag pattern to prevent dashboard refresh loops.
- **Read all secrets from env — hardcode nothing.**

## 3. Self-running behavior

Runs as a scheduled autonomous loop — no human button in automated mode; it places and closes trades on its own.

**BUT:** it emits a daily digest and trips alerts. **Hands-off on decisions, never hands-off on monitoring** — one human must be able to see if it breaks.

## 4. Non-negotiable seatbelts

These are enforced in code, carried into the live phase, and never silently dropped.

1. **Paper-first gate.** Runs on Alpaca paper only until the live gate (§7) is explicitly cleared. Code must `assert` the paper endpoint and refuse to run live before then.
2. **Public data only.** No logging into, scraping, or pulling from any paywalled/subscription service (CNBC Investing Club, Stocks.News paid tier, etc.). No handing the system any brokerage or subscription login. Advisor signals come from public sources only.
3. **Circuit breakers.**
   - Daily-loss limit.
   - Max-drawdown kill switch that halts all new buys and notifies the operator if the account falls **15% below its baseline**. Auto-trips, no human needed.
4. **Caps.**
   - Max **10% per single position**.
   - Max one open position per ticker.
   - Sector-concentration ceiling even though all-sector.
   - **Max ~5 trades/day.**
5. **Liquidity floor.** No names under **$5** or thin average volume (< 500k avg daily volume).
6. **No leverage, margin, shorting, or options** until equities are proven and the operator explicitly enables them.
7. **Keys server-side only.** Operator generates and pastes Alpaca keys (paper set, later live set) into backend env; the system never requests or handles keys.

## 5. Sources (config-driven & swappable)

All signal feeds are defined in **one config object** so advisors/feeds can be added or removed without code changes. Each maps to a normalized, weighted signal.

**Currently wired (public-only):**
- Cramer public mentions (news/sentiment API with a Jim Cramer filter)
- Analyst up/downgrades
- Congressional disclosures (Senate/House periodic transaction reports)
- 13F institutional holdings disclosures

**Adding a new advisor** = a single config entry, nothing else.

## 6. Honesty & measurement

- **Always benchmark performance against simply holding SPY** over the same period.
- Log every decision with the signals that drove it and its forward outcome.
- Maintain a **per-signal hit-rate tracker** so weights are tuned by evidence, not conviction.
- **All reports state results plainly and must not flatter the strategy.** If it's losing or trailing SPY, say so in the numbers.

## 7. The live-money gate (bright line)

Before one real dollar trades, **ALL** must be true:

- (a) A multi-week paper proving run completed.
- (b) The strategy demonstrably is not bleeding and its benchmark comparison is reviewed.
- (c) All circuit breakers tested and confirmed working.
- (d) Operator gives an explicit, separate go.

Then scale in a **small live slice first**, growing within the $25k only as it earns trust.

This charter governs **paper now and live later**; when we set "real parameters," update this document (versioned) — never bypass it.

---

## Changelog

- **v0.1 — 2026-05-28** — Initial charter. Governs Cramer Mirror one-week paper experiment. Public sources: Cramer mentions, analyst up/downgrades, congressional disclosures, 13F.
