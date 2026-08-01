# Camp & Master Analysis Report — ropsalons.com

**Report date:** August 1, 2026
**Reporting window:** Last 30 days (≈ July 1 – July 31, 2026)
**Comparisons:** Month-over-month (vs. June 1 – 30, 2026) and Year-over-year (vs. July 1 – 31, 2025)
**Source:** Six Overview-dashboard screenshots (mobile), captured July/August 2026

---

## 1. Executive summary

July 2026 was a breakout month for ropsalons.com on every headline metric. Traffic roughly tripled month-over-month (Total Users +291%, Sessions +162%) and grew 3–6× year-over-year (Total Users +536%). Bookings Completed jumped from 90 in June to **865** in July (+861%), which is the single most important business result in this data.

Two caveats temper the headline numbers:

1. **The growth is spike-driven, not steady.** The daily user trend shows large one-day surges (notably ~1,170 total users on 07/09 and 839 on 07/23) followed by pullbacks, with a baseline settling around 500–650 total users/day by month end. This pattern is consistent with campaign or promotional pushes rather than organic compounding growth.
2. **Several tracking anomalies undermine confidence in the funnel data** (see §5). Until they are resolved, funnel-stage ratios should be treated as directional, not precise.

There are also **11 unresolved active alerts** on the dashboard that need triage.

---

## 2. Headline metrics — last 30 days

| Metric | Last 30 days | vs. June 2026 (MoM) | vs. July 2025 (YoY) |
|---|---:|---:|---:|
| Total Users | 19,120 | +291% (prev. 4,886) | +536% (prev. 3,008) |
| Active Users | 10,952 | +182% (prev. 3,886) | +298% (prev. 2,754) |
| New Users | 8,474 | +150% (prev. 3,395) | +248% (prev. 2,433) |
| Sessions | 10,803 | +162% (prev. 4,118) | +229% (prev. 3,284) |
| Page Views | 16,996 | +143% (prev. 6,987) | +201% (prev. 5,649) |
| Bookings Completed | 865 | +861% (prev. 90) | +100% (prev. 0) |
| Active Alerts | 11 unresolved | — | — |

Derived ratios (approximate):

- **Booking conversion:** 865 bookings / 10,803 sessions ≈ **8.0% per session**; 865 / 19,120 total users ≈ **4.5% per user**.
- **Pages per session:** 16,996 / 10,803 ≈ **1.57** — low; most sessions view one or two pages.
- **New-user share:** 8,474 / 19,120 ≈ **44%** of the audience is new this period, confirming that acquisition (not retention) is driving the growth.

---

## 3. Daily user trend (30d)

- **07/01:** month opens high (~930 total users), then falls sharply to a trough of ~200 around 07/05–07/06.
- **07/09:** the month's biggest spike, ~1,170 total users (~650 active) — likely a campaign, promotion, or press moment. Worth identifying and repeating.
- **07/10–07/17:** decay from the spike down to a ~450–550 baseline.
- **07/18–07/23:** two secondary spikes; 07/23 hit 839 total / 329 active users.
- **07/25:** local low of 460 total / 271 active.
- **07/26–07/31:** recovery and stabilization around ~600–630 total / ~370 active users per day.

Takeaway: each spike lifts the subsequent baseline only modestly. The gap between Total and Active users widens during spikes, meaning surge traffic engages less than baseline traffic. The end-of-month baseline (~600/day) is nonetheless well above the start-of-June levels implied by the MoM comparison, so some of the gains are sticking.

---

## 4. Booking funnel (30d)

Approximate event volumes from the funnel chart, largest to smallest:

| Funnel event | Approx. volume |
|---|---:|
| Check Availability | ~18,000 |
| page_view | ~17,000 |
| session_start | ~10,800 |
| first_visit | ~8,500 |
| View Service | ~7,100 |
| Cart Created | ~4,400 |
| user_engagement | ~3,000 |
| Add to Cart | ~2,800 |
| **Bookings Completed** | **865** |

Reading it as a funnel: roughly **7,100 service views → 4,400 carts → 865 completed bookings**, i.e. about **20% of carts convert** and about **12% of service views end in a booking**. The steepest drop is **cart → booking (~80% abandonment)** — this is the highest-leverage stage to attack (checkout friction, deposit requirements, reminder/abandonment flows).

---

## 5. Data-quality and tracking flags

These anomalies should be fixed before the funnel numbers are used for decisions:

1. **"Check Availability" (~18k) exceeds page_view (~17k).** An interaction event should not outnumber page views. The event is probably firing multiple times per interaction (e.g., on every calendar re-render or date change) and is inflating the top of the funnel.
2. **Cart Created (~4,400) exceeds Add to Cart (~2,800).** A cart should not exist more often than an item is added to one. Either "Cart Created" auto-fires (e.g., on page load) or "Add to Cart" is under-tracked.
3. **Sessions (10,803) is slightly below Active Users (10,952).** Normally each active user generates at least one session; this inversion suggests a definition mismatch or attribution gap between the two metrics.
4. **YoY Bookings shows "+100%" against a prior of 0.** Booking tracking did not exist (or the booking flow did not exist) in July 2025 — the YoY booking growth figure is not meaningful and should not be quoted.
5. **The MoM booking base of 90 (June)** suggests the booking flow or its tracking launched very recently; the +861% figure is real growth but off a partial-month or early-launch base.
6. **11 unresolved active alerts** are outstanding on the dashboard and should be triaged — they may relate to the anomalies above.

---

## 6. Recommendations

1. **Identify what drove the 07/09 spike** (campaign, social post, press) and systematize it — it is the clearest demand lever in the data.
2. **Attack cart abandonment** (~80% of carts don't convert): simplify checkout, review deposit/payment friction, and add abandoned-cart reminders (email/SMS).
3. **Fix event tracking** for Check Availability, Cart Created, and Add to Cart, and reconcile the Sessions vs. Active Users definitions, so next month's funnel is trustworthy.
4. **Triage the 11 unresolved alerts** this week.
5. **Shift some focus from acquisition to retention:** 44% of users are new and pages/session is only 1.57. Post-booking rebooking prompts and a returning-client flow would compound July's acquisition gains.
6. **Re-baseline expectations for August:** the honest run-rate is the end-of-July baseline (~600 total users/day, ~28 bookings/day), not the spike days.
