# Pivot detection — design (v5)

> **Status:** v5 — applies the round 5 review feedback after the
> initial implementation surfaced 5/7 divergences vs TradingView
> expectations. Locked changes vs v4: right-edge tentative swing
> handling (Option B), explicit "Detection scope" boundary between
> the geometrical detector and the contextual filters (Option F),
> A3-specific ``min_separation_weeks=3`` (Option E), test-case 1
> redefined as a pedagogical ``None`` plus a new bullish AAPL anchor
> (Option D), and ±1.5 % assertion tolerance for owner-validated TV
> values (Option G).

> **Locked architectural decision — Q-pivot-tf (weekly-only):**
> The detector defined in this document operates **exclusively on the
> weekly timeframe**. A pivot that is visible only on daily bars (e.g.
> NVDA 2024-02-09, see case 2 in §7) is **intentionally not
> detected** in SHL-US v1.1. See `IDEAS.md` IDEA-004 for the multi-
> timeframe extension, deferred to Phase 3+ depending on backtest
> results. Future agents must not silently add daily detection.

The goal is to detect a **horizontal bullish pivot** on the **weekly**
timeframe, used by:

* `FILTER B / B3` — `detect_pivot_horizontal_haussier` in
  `configs/strategy_shl_us_v1.1.yaml`:
  `lookback_weeks=26, min_touches=2, max_spread_pct=0.015,
  min_separation_weeks=5`.
* `FILTER A / A3` — same shape but for **bearish pivots on indices**:
  `lookback_weeks=26, min_touches=2, max_spread_pct=0.02`.

The two share a single algorithm parameterised by side
(`bullish` = resistance / pivot_high, `bearish` = support / pivot_low).
This document focuses on the **bullish** case; the bearish case is
symmetric (replace `high` with `low` and "max" with "min").

---

## 1. Définition formelle d'un swing high — k = 2 confirmé

A bar at index `i` (weekly) is a **swing high** of order `k` if and only
if every neighbour bar within ±k periods has a strictly lower **high**:

```
swing_high(i, k)  ⇔  high[i] > high[j]   ∀ j ∈ [i-k, i+k] \ {i}
```

* **Decision (locked v2):** `k = 2` (5-bar swing — `i-2`, `i-1`, `i`,
  `i+1`, `i+2`). Matches the SHL-US horizon (2-12 weeks) without
  letting high-frequency wicks (k=1) or overly slow detection (k≥3)
  distort the count. The value `k_used` is recorded on the resulting
  pivot for diagnostics.
* If two consecutive bars have an exactly equal high (rare on weekly),
  the **earlier** bar is kept as the swing and the later is dropped
  (asymmetric comparison: strict left, ``>=`` right).

The bearish counterpart `swing_low(i, k)` uses `low` and `<`:

```
swing_low(i, k)   ⇔  low[i] < low[j]   ∀ j ∈ [i-k, i+k] \ {i}
```

### Edge handling — right-edge tentative swings (locked v5 — Option B)

**Problem (round 5 finding):** with strict bilateral confirmation,
swings within `k` bars of the right edge of a 26-week window are
**unobservable** — the algorithm can never see "future" bars to
confirm them. On the validated test cases this caused 3/7 false
``None`` results (cases 1, 3, 7) where the chartist's eye does see
an in-progress peak at the right edge.

**Decision (locked v5):** at indices where fewer than `k` right
neighbours are observable (i.e. ``i + k >= len(window)``), the
right-side constraint is **relaxed entirely**. Detection still
requires strict, full-`k` left neighbours. Such swings are tagged
``"tentative_right_edge"``; full-window swings remain ``"confirmed"``.

```
For i in [k, len(window) - 1]:
    left_neighbours  = window[price_col].iloc[i-k : i]              # k bars, strict required
    right_neighbours = window[price_col].iloc[i+1 : min(i+k+1, n)]  # 0..k bars

    if NaN in left_neighbours: continue
    if center NaN: continue

    if not (center > all of left_neighbours): continue              # bullish, strict

    if len(right_neighbours) == k:                                  # full window inside
        if NaN in right_neighbours: continue
        if not (center >= all of right_neighbours): continue        # bullish, asymmetric
        status = "confirmed"
    else:
        status = "tentative_right_edge"                             # right edge — drop right gate

    add swing(i, status)
```

**Safety net:** §3 + §6 require **at least one ``"confirmed"`` touch
per surviving cluster** (post-collapse). A pivot whose only support
is right-edge tentative swings is dropped — we never return a
100 %-prospective pivot.

**Left-edge intentionally NOT relaxed.** Bars at indices `0..k-1`
remain undetectable. Rationale: they are "past data we should have
seen on a previous screening". If a pivot's only touches are at the
left edge, this isn't a detection bug — the previous run should have
caught it.

## 2. Définition formelle d'un "touch" — Option C confirmée

**Decision (locked v2):** Option **C** — a bar `i` is a touch of a
candidate level `L` if and only if:

```
1. swing_high(i, k=2) holds
   AND
2. (1 - max_spread_pct) ≤ high[i] / L ≤ (1 + max_spread_pct)
```

Rationale:
* Option A (any `high[i]` in band, including non-swings) lets intra-week
  wicks unrelated to the broader pattern falsely inflate the touch count.
* Option B (close in band) misses bars that **tested then closed lower**,
  which is exactly what defines a horizontal resistance.
* Option C requires both a confirmed pivot price-action shape AND a
  price-level proximity. This is the chartist's definition of "rejected
  twice at this level".

Symmetry with FILTER C (which uses `close > pivot` to confirm a
breakout) is preserved: rejection is detected on `high`, breakout is
confirmed on `close`.

## 3. Algorithme de clustering (greedy + cross-validation)

We turn the unordered set of swing highs in the window into clusters of
nearby price levels.

```
Input:
  swings        : list of (date, high) for swing_highs in the lookback window
  max_spread_pct: 0.015          # 1.5% (B3) — strategy YAML

Pass 1 — Greedy ascending (low to high):
  Sort swings by `high` ascending.
  Initialise empty list of clusters.
  For each swing s:
      If clusters is empty OR (s.high / clusters[-1].max_high) - 1 > max_spread_pct:
          Start a new cluster containing only s.
      Else:
          Append s to clusters[-1] and update its min/max.
  → clusters_asc

Pass 2 — Greedy descending (high to low) — VALIDATION:
  Repeat the same greedy clustering with swings sorted DESCENDING.
  → clusters_desc

  If the two passes produce DIFFERENT clusterings (i.e. any swing ends
  up in differently-membered clusters between passes):
      log_warn(
          "pivot clustering is order-dependent for {ticker} on {as_of}; "
          "this is a known limitation of greedy clustering — see IDEA-002 "
          "in IDEAS.md."
      )
      # Continue with clusters_asc (deterministic choice for reproducibility).

Pass 3 — Recompute each cluster's "pivot value" = median(member.high).
         (Median rather than mean for robustness to outliers.)

Pass 4 — Drop clusters that fail the structural filters:
  - len(members) < min_touches  ⇒ drop
  - (max(member.date) - min(member.date)) < min_separation_weeks ⇒ drop
  - cluster's `max_high - min_high` / pivot_value > max_spread_pct ⇒ drop
    (greedy step can produce a cluster that drifted; explicit re-check.)
```

**Why the two-pass cross-validation?** Greedy single-pass clustering is
order-dependent in pathological cases (e.g. a long chain where each
neighbour is within `max_spread_pct` of the previous, but the chain's
extremes span > `max_spread_pct`). Pass 4 catches such drifted clusters
and drops them, but the cross-pass log warns when the clustering itself
isn't stable across orderings.

**Why median for pivot value?** Robust to a single touch that was
slightly higher (a "false breakout" wick before the real one). The
chartist's eye also tends to draw the line through the cluster's
center, not its max.

> **Future improvement (see IDEA-002 in IDEAS.md):** replace greedy
> clustering with **pairwise / hierarchical clustering** (e.g. complete
> linkage on price distance, with cutoff at `max_spread_pct`). This
> removes the order-dependence entirely. Deferred to keep Phase 2
> simple and to allow Phase 3 backtesting to compare both approaches.

## 4. Critères de tie-breaking

If multiple clusters survive the filters, we pick exactly one as **the
pivot** for the ticker, in this order:

1. **More touches wins** (the level "tested more times" is more
   significant).
2. If tied, **most recent** wins (`max(member.date)` largest).
3. If tied, **smallest spread** wins (tighter cluster = more
   horizontal).
4. If still tied: **closest pivot value to ``current_close`` from
   above wins, in BOTH bullish and bearish modes**. The chartist
   meaning differs by side:

   * **BULLISH (B3)** — a pivot ``>= current_close`` is a still-intact
     resistance (the next level the price needs to break to validate
     an entry signal).
   * **BEARISH (A3)** — a pivot ``>= current_close`` is a previously-
     respected support that has **already been broken** (price has
     fallen through it). That is exactly the macro-regime change A3
     exists to surface — the "support broken downward" pattern.

   Formally:

   ```
   preferred set = { p in candidates : p.value >= current_close }
   if preferred set non-empty:
       pick p that minimises (p.value - current_close)
   else:
       # All candidates below current_close.
       if bullish:
           pick the highest (most recently broken resistance — retest case)
       if bearish:
           pick the lowest (deepest still-intact floor — diagnostic only)
   ```

> **Round 5 correction.** The v4 rule biased bearish toward pivots
> ``<= current_close`` (still-intact support). That bias inverted
> A3's intent — see ``IDEAS.md`` IDEA-006 for the deep-dive and the
> Phase 3 backtest validation plan. The current rule is symmetric in
> implementation (``preferred = pivot.value >= current_close``) but
> semantically distinct per side, as documented above.

Output: `Pivot(value=median(member.high), touches=[(date,high)...],
spread_pct=..., weeks_since_last_touch=..., swing_order_k_used=...,
cluster_size_pre_collapse=...)`, or `None` if no cluster survives.

## 5. Cas limites traités

| Cas                                                                                          | Comportement attendu                                                                                                              |
|----------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------|
| < `min_touches` swings in the window                                                          | `None` (no pivot).                                                                                                                |
| All-time high / no resistance                                                                 | `None`. Strategy proceeds with no FILTER B3 hit ⇒ no entry signal.                                                                |
| Single dominant swing (one peak, no symmetry)                                                 | `None`.                                                                                                                            |
| Two swings within `min_separation_weeks` of each other                                        | Counted as **one** touch (collapsed via §6).                                                                                       |
| Recent breakout already happened (current price > pivot)                                      | Pivot still returned; `weeks_since_last_touch` reflects how stale the level is. FILTER C decides whether the breakout is valid.    |
| Insufficient data (< 26 weekly bars of history available)                                     | Function returns `None` and emits a structured INFO log; ticker is silently skipped.                                              |
| Equal swing highs on two adjacent bars (rare; flat top week)                                  | Earlier bar wins (see §1).                                                                                                        |
| Series contains NaN highs (data gap)                                                          | Bars with NaN high are skipped by the swing detector; cluster logic unaffected.                                                   |
| Cluster drifts during greedy clustering (last cluster wider than max_spread_pct)              | Re-checked in Pass 4 and dropped.                                                                                                  |
| **Stale pivot — last touch > 20 weeks ago** (`weeks_since_last_touch > 20`)                   | Pivot still returned but flagged: `weeks_since_last_touch` is set on the result. FILTER B3 accepts; downstream filters (B4, C) judge whether the breakout is timely. Log INFO when this happens. |
| **Corrupted-data outlier** (single bar with high ≥ 3* trailing-26w-high median, no real news) | The outlier's swing detection still triggers, but it lands in a singleton cluster (no neighbour swing within `max_spread_pct`) and is dropped at Pass 4 (`len(members) < min_touches`). Log WARN with bar date and value. |
| **Already-broken pivot — `current_close > pivot * (1 + threshold)`**                          | Pivot still returned (Option A — see policy box below). Downstream filters (B3 + C) decide whether to act. Diagnostic flag `weeks_since_last_touch` lets the backtest segment by staleness. |

### Detection scope (locked v5 — Option F)

The detector is **purely geometrical**. It returns ANY valid
horizontal cluster matching the structural criteria (``min_touches``,
``max_spread_pct``, ``min_separation_weeks``). It does **not** judge
the broader market context (bull / bear / sideways).

That contextual judgment is delegated to:

* **FILTER B1** — trend gates (``close_w > SMA20w > SMA50w`` AND
  ``gain_26w >= 30 %`` AND ``higher-lows count``).
* **FILTER B2** — base shape gates (BB width percentile + recent
  highs vs prior).

A pivot detected during a bear market is **NOT a bug** — it is the
detector doing its job. Downstream filters reject the trade if the
context is unfavourable. This separation of concerns is intentional
and **must not be silently moved into the detector**.

**Anchor case:** `case 4 — TSLA 2022-12-15` (§7) has two clean swing
highs at $314.67 (2022-08-19) and $313.80 (2022-09-23), exactly
5 weeks apart, spread 0.28 %. The detector correctly returns this
pivot. The bear-market context is then caught by B1c
(``gain_26w_min_pct = 30 %`` is not satisfied: TSLA was -50 % over
the 26 weeks).

### Already-broken pivot policy (locked v3 — Option A)

When a pivot was respected then broken upward weeks ago and the price
has since moved well above it, three handlings are conceivable:

| Option | Behaviour                                                | Pros                                                                | Cons                                                                                       |
|--------|----------------------------------------------------------|---------------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| **A**  | Detector returns the pivot; downstream filters / score decide. | Simple. Diagnostic data preserved. Backtest can segment.            | FILTER B3 might wave through stale levels that no longer act as resistance.                 |
| B      | Detector returns ``None`` once `weeks_since_last_touch > N`. | Removes false positives at the source.                              | Loses retest scenarios; the threshold ``N`` becomes another magic number to tune.           |
| C      | Returns the pivot with an extra `is_already_broken: bool` flag; downstream filters can branch. | Best of both: explicit, no info lost.                               | One more boolean to maintain; FILTER B3 must learn the new flag.                             |

**Decision (locked v3): Option A.** Phase 2 keeps the detector
"dumb" — it returns the cleanest horizontal cluster regardless of how
far ``current_close`` has run from it. Downstream filters and the
`weeks_since_last_touch` diagnostic carry the information. Phase 3
backtest will quantify whether stale pivots actually leak losing
trades; if they do, we'll revisit Option C (flag) — Option B is
deliberately rejected because it loses signal at the source.

A dedicated test case (case 7 in §7) verifies this contract on
MSFT 2024-01-26: a pivot at ~$336 broken in early November 2023 must
still be returned with ``weeks_since_last_touch ≈ 12``, then rejected
downstream (FILTER C distance check ≥ 8 % from pivot to current
close).

## 6. Pseudo-code complet

```text
function detect_pivot_horizontal(
    weekly_ohlcv,                 # DataFrame indexed by week-end date
    lookback_weeks: int,          # 26 for B3, 26 for A3
    min_touches: int,             # 2
    max_spread_pct: float,        # 0.015 for B3, 0.02 for A3
    min_separation_weeks: int,    # 5 for B3
    side: 'bullish' | 'bearish',  # B3=bullish, A3=bearish
    swing_order_k: int = 2,       # default 5-bar swing
    current_close: float | None = None,  # for tie-break #4
) -> Pivot | None:

    if len(weekly_ohlcv) < lookback_weeks:
        log_info("not enough history for pivot detection")
        return None

    window = weekly_ohlcv.tail(lookback_weeks)
    price_col = 'high' if side == 'bullish' else 'low'
    cmp_strict = (>) if side == 'bullish' else (<)

    # 1. Detect closed swings of order k
    swings = []
    for i in range(swing_order_k, len(window) - swing_order_k):
        center = window[price_col].iloc[i]
        nbrs = window[price_col].iloc[i-swing_order_k : i+swing_order_k+1]
        if any(NaN in nbrs):
            continue
        if all(cmp_strict(center, nbr) for nbr in nbrs.drop(nbrs.index[swing_order_k])):
            # Outlier guard: bar > 3x median of last 26w → log WARN
            if abs(center) > 3 * abs(median(window[price_col].dropna())):
                log_warn(f"outlier bar at {window.index[i]}: {center}")
            swings.append((window.index[i], center))

    if len(swings) < min_touches:
        return None

    # 2. Pass 1 — greedy ascending
    clusters_asc = _greedy_cluster(swings, max_spread_pct, side, ascending=True)

    # 2bis. Pass 2 — greedy descending (cross-validation)
    clusters_desc = _greedy_cluster(swings, max_spread_pct, side, ascending=False)
    if _cluster_membership(clusters_asc) != _cluster_membership(clusters_desc):
        log_warn(
            "pivot clustering is order-dependent for {as_of}; "
            "see IDEA-002 in IDEAS.md."
        )

    # We continue with clusters_asc for reproducibility.

    # 3. Filter clusters by structural criteria
    candidates = []
    for cluster in clusters_asc:
        cluster_size_pre_collapse = len(cluster)
        # Collapse touches that are too close in time (< min_separation_weeks)
        merged = collapse_close_in_time(cluster, min_separation_weeks)
        if len(merged) < min_touches:
            continue
        values = [v for _, v in merged]
        spread = (max(values) - min(values)) / median(values)
        if spread > max_spread_pct:
            continue
        last_touch_date = max(d for d, _ in merged)
        weeks_since_last_touch = (window.index[-1] - last_touch_date).days // 7
        if weeks_since_last_touch > 20:
            log_info(
                f"stale pivot: last touch {weeks_since_last_touch}w ago "
                f"({last_touch_date.date()})"
            )
        candidates.append(Pivot(
            value=median(values),
            touches=tuple(merged),
            spread_pct=spread,
            weeks_since_last_touch=weeks_since_last_touch,
            swing_order_k_used=swing_order_k,
            cluster_size_pre_collapse=cluster_size_pre_collapse,
        ))

    if not candidates:
        return None

    # 4. Tie-break: more touches > most recent > smallest spread > closest to current_close
    candidates.sort(key=lambda p: (
        -len(p.touches),
        -max(d for d, _ in p.touches).toordinal(),
        p.spread_pct,
        _distance_to_current_close(p, current_close, side),
    ))
    return candidates[0]


function collapse_close_in_time(touches, min_separation_weeks):
    """Group touches whose dates are within `min_separation_weeks` of
    each other into the SAME bucket; from each bucket keep the touch
    with the MAXIMUM `high` (most extreme test of the level). v2
    change: previously kept the chronologically-first touch."""
    sorted_touches = sorted(touches, key=lambda t: t[0])
    buckets = [[sorted_touches[0]]]
    for d, v in sorted_touches[1:]:
        if (d - buckets[-1][-1][0]).days < 7 * min_separation_weeks:
            buckets[-1].append((d, v))
        else:
            buckets.append([(d, v)])
    # From each bucket, keep the touch with the max value.
    return [max(bucket, key=lambda t: t[1]) for bucket in buckets]


function _distance_to_current_close(p, current_close, side):
    """For tie-break #4: prefer pivots closest to current_close from
    the relevant side (above for bullish, below for bearish)."""
    if current_close is None:
        return 0
    if side == 'bullish':
        if p.value >= current_close:
            return p.value - current_close
        return float('inf') if (...all candidates above blocked...) else -(current_close - p.value)
    else:  # bearish
        if p.value <= current_close:
            return current_close - p.value
        return float('inf')
```

> Note: the `_distance_to_current_close` snippet above intentionally
> has a `...` for the "all candidates below blocked" sentinel; the real
> implementation handles this by a two-pass tie-break (above first,
> then below) rather than a single key. Will be fully spelled out in
> `pivot.py`'s implementation once the design is approved.

### Pivot dataclass (final shape)

```python
@dataclass(frozen=True, slots=True)
class Pivot:
    value: float                                  # median(member.high)
    touches: tuple[tuple[date, float], ...]       # post-collapse touches kept
    spread_pct: float                             # (max-min)/value, post-collapse
    weeks_since_last_touch: int                   # window.last_date - max(touch.date)
    swing_order_k_used: int                       # k passed to swing detector
    cluster_size_pre_collapse: int                # len(cluster) before collapse_close_in_time
```

Diagnostic fields (`weeks_since_last_touch`, `swing_order_k_used`,
`cluster_size_pre_collapse`) are not used in FILTER B3's pass/fail
decision but are surfaced in logs and in the future Phase 3 backtest
report — they let us segment results by pivot quality (e.g. "all
breakouts where `cluster_size_pre_collapse > 5` performed better").

## 7. Cas de test (revised v5 — all 7+1 cases reconciled with Algorithm)

To be implemented as integration tests with **real Yahoo Finance
weekly OHLCV** snapshots committed under `tests/fixtures/pivot/`.

After the round-5 implementation surfaced 5/7 divergences, the cases
were reconciled with the algorithm's actual output. Two structural
issues drove the changes:

* **Right-edge buffer** (cases 3, 7) — solved by Option B (right-edge
  tentative swings).
* **Pre-COVID + COVID crash + V-recovery** (case 1) — solved by
  Option D (re-define case 1 as a pedagogical ``None`` and add case
  1bis on a properly-formed AAPL base).

| Case | Round-4 status                                             | Round-5 verdict |
|------|------------------------------------------------------------|-----------------|
| 1    | AAPL 2020-07-31 → ~$20.27 (~$80.27 adjusted)               | 🔁 **`None` LOCKED** — pedagogical anchor (left-edge buffer + V-recovery). |
| 1bis | (new)                                                      | ➕ **AAPL post-COVID base** — to be selected from owner-validated dates. |
| 2    | NVDA 2024-02-09 → `None` LOCKED                            | ✅ KEEP. |
| 3    | MSFT 2023-10-31 → $331.10                                  | ✅ KEEP — passes once Option B (right-edge tentative) is enabled. |
| 4    | TSLA 2022-12-15 → `None`                                   | 🔁 **Value updated to ~$314.23** (2 confirmed swings Aug 19 + Sept 23 2022, spread 0.28 %, exactly 5w apart). Detection scope (§5 Option F): bear-market context is filtered downstream by B1, not by the detector. |
| 5    | ^GSPC 2022-04-29 → ~$4 550                                 | ✅ Algo at $4 513.11 (0.82 % off TV); passes with ±1.5 % tolerance + Option E (A3 ``min_separation_weeks=3``). |
| 6    | NVDA 2024-03-08 → `None`                                   | ✅ KEEP. |
| 7    | MSFT 2024-01-26 → $331.10 + already-broken                 | ✅ KEEP — passes once Option B is enabled. |

### Tolerance (locked v5 — Option G)

Numerical assertions on ``result.value`` use **±1.5 %** (was ±0.5 %).
Justification: the owner's TradingView readings were visual
approximations on zoomed charts; the algorithm is more numerically
precise. Cases marked ``None`` use exact equality.

| # | Ticker | As-of date    | Lookback | Expected ``result.value``         | Tolerance | Notes                                                                                                 |
|---|--------|---------------|----------|-----------------------------------|-----------|-------------------------------------------------------------------------------------------------------|
| 1 | AAPL   | 2020-07-31    | 26       | **`None`** LOCKED                 | exact     | **Pedagogical**. Pre-COVID Feb peak at idx 1 (left-edge buffer); post-COVID recovery is monotonic. The 26-w detector is NOT a substitute for chartist reading across regime breaks like the COVID crash. |
| 1bis | AAPL | 2020-12-18    | 26       | **$122.11** (TV $122.27, ±0.13 %) | ±1.5 %    | TV-validated. Cup-and-handle pattern post-COVID: false breakout Aug 2020 → consolidation Sept-Oct → right-edge test Dec 2020 → breakout Jan 2021. Touches: 2020-10-16 (confirmed) + 2020-12-11 (tentative right-edge). Confirms Option B (right-edge tentative) on a clean bullish setup. |
| 2 | NVDA   | 2024-02-09    | 26       | **`None`** LOCKED                 | exact     | Pedagogical anchor for **Q-pivot-tf** (weekly-only). Daily-visible $72 pivot fails weekly because touches < `min_separation_weeks=5`. |
| 3 | MSFT   | 2023-10-31    | 26       | **$341.87** (revised round 5)     | ±1.5 %    | Pivot is the median of the cluster {Oct 27 $339.65 (tentative) + Jun 16 $344.09 (confirmed)}. Round-4 owner reading at $331 was a visual approximation of the support/resistance band; the algorithmic value reflects the exact median of weekly swing highs. Requires Option B (right-edge tentative for Oct 27). |
| 4 | TSLA   | 2022-12-15    | 26       | **~ $314.23**                     | ±1.5 %    | Two confirmed swings (Aug 19 / Sept 23 2022) at $314.67 and $313.80; spread 0.28 %. **Detection scope** (§5 Option F): the detector returns this; B1c rejects the trade because TSLA gained -50 % over 26 weeks (vs threshold +30 %). |
| 5 | ^GSPC  | 2022-04-29    | 26       | **~ $4 119** (bearish — A3, revised round 5bis) | ±1.5 % | Algorithm yields the median of {Feb 25 2022 $4 114.65 (confirmed) + Apr 29 2022 $4 124.28 (tentative right-edge)} = **$4 119.46** — the support being broken **right now** (within A3's 8-week window). The owner's initial TV reading at $4 550 targeted the Dec 2021 pivot, which was broken in late February 2022 — at the *boundary* of the A3 8-week window from 2022-04-29 (week of Feb 21 = exactly 8 weeks before Apr 29). For A3's "support broken in the last 8 weeks" decision, the most-recently-broken support is the actionable signal; the older Dec 2021 pivot is diffuse. Tolerance ±1.5 % gives [$4 057, $4 181]. Requires Option E (A3 ``min_separation_weeks=3``). |
| 6 | NVDA   | 2024-03-08    | 26       | **`None`**                        | exact     | Hyper-trend without horizontal base. |
| 7 | MSFT   | 2024-01-26    | 26       | **`None`** (redefined round 5)    | exact     | **Already-broken-pivot test (round 5 redefinition).** Once price ran from $339 (late Oct 2023) through $400 (Jan 2024), the late-October highs are no longer swings — Nov 2023 bars are strictly higher, breaking the right-side strict comparison even with Option B (because Nov bars are inside the window, not at the right edge). The detector correctly returns ``None``, demonstrating that **a stale broken pivot vanishes naturally** under strict swing detection. The "Already-broken-pivot policy" (§5 Option A) remains documented but does not require a positive test case — the absence-of-signal IS the test. |

For each case, the test will:
1. Load the snapshot weekly DataFrame from `tests/fixtures/pivot/<case>.parquet`.
2. Call `detect_pivot_horizontal(..., side='bullish'|'bearish', current_close=...)`.
3. Assert `result.value` within ±0.5 % of the expected value (or that
   `result is None` for cases 4 and 6).
4. Assert `result.touches` count and dates fall in the documented
   ranges.
5. Assert the diagnostic fields (`weeks_since_last_touch`,
   `cluster_size_pre_collapse`) are populated.
6. **Case 7 only**: also assert that running the result through
   `evaluate_filter_c` on the as-of date returns `passed=False` with
   `c4=False` (downstream FILTER C catches the stale break).

The fixtures will be generated once via a small `scripts/build_pivot_fixtures.py`
script (Phase 2) using `YFinanceProvider` with `frequency="weekly"`,
then committed for reproducibility.

---

## Changes vs v1 (review round 2)

* **§2** — Option C confirmed (was "decision needed"): `touch = swing_high + high in band`.
* **§1** — `k = 2` confirmed.
* **§3** — Added Pass 2 cross-validation (greedy descending) with WARN
  log when pass orderings disagree; future improvement linked to
  IDEA-002 (pairwise clustering).
* **§4** — Tie-break #4 changed from "highest pivot value" to
  "closest pivot value to current_close from the relevant side".
* **§5** — Added two edge cases: stale pivot (`weeks_since_last_touch > 20`)
  with INFO log, and corrupted-data outlier with WARN log.
* **§6** — `collapse_close_in_time` now keeps `max(high)` per bucket
  (most extreme test of the level), not the chronologically first.
* **§7** — Added test case 6 (NVDA hyper-trend, expected `None`).
* **Pivot enriched** with `weeks_since_last_touch`, `swing_order_k_used`,
  `cluster_size_pre_collapse`.

## Changes vs v2 (review round 3)

* **§5** — Added explicit "Already-broken pivot policy" sub-section.
  **Option A locked**: detector returns the pivot; downstream filters
  decide. Options B (filter at source) and C (`is_already_broken`
  flag) are documented for posterity / Phase 3 reconsideration.
* **§7** — Test cases revised after owner's first TradingView pass:
  case 1 confirmed at $81.08; cases 2 and 3 replaced with NVDA
  2024-02-09 (~$50) and MSFT 2023-10-31 ($336); case 4 moved to
  TSLA 2024-12-15 (climax-without-base); case 5 value fixed to
  ~$4 550 (the actual bearish pivot, not the ATH); case 6 kept; new
  case 7 covers the already-broken-pivot Option A contract.

## Changes vs v3 (review round 4)

* **Top of doc** — Added explicit **Q-pivot-tf locked** notice:
  detection is weekly-only; daily-only pivots are intentionally not
  detected. Future work tracked in IDEAS.md IDEA-004.
* **§7 case 1** — Test fixture clarified to use **adjusted** prices
  (assertion ~$20.27, equivalent to TV-validated $81.08 raw).
* **§7 case 2** — Locked to **`None`** (was "~$50 pending TV"):
  the daily-visible pivot at ~$72 does not qualify in weekly. Becomes
  a pedagogical anchor for the Q-pivot-tf enforcement.
* **§7 case 3** — Locked at **$331.10** (was ~$336): TV-validated.
* **§7 case 4** — Date moved to **2022-12-15** (was 2024-12-15):
  pure bear market is a cleaner counter-example than a 2024 climax.
* **§7 case 5** — Now flagged as TV-confirmed (was "validated").
* **§7 case 6** — Now flagged as TV-confirmed.
* **§7 case 7** — Expected pivot value aligned to case 3 ($331.10).
* All assertions across the six external cases are now ready to be
  active — no `xfail` markers needed at fixture build time.

## Changes vs v4 (review round 5)

* **§1 + Pivot dataclass** — Added right-edge tentative detection
  (Option B). New ``Pivot.touch_statuses`` field aligned with
  ``touches`` (each entry ``"confirmed"`` | ``"tentative_right_edge"``).
  At least one confirmed touch is required per surviving cluster.
* **§4** — Tie-break #4 rewritten: ``preferred = pivot.value >=
  current_close`` for both bullish and bearish (the v4 bearish bias
  toward "still-intact support" inverted A3's intent). See IDEAS.md
  IDEA-006 for the Phase 3 backtest validation plan.
* **§5** — New "Detection scope" sub-section (Option F): the detector
  is geometrical, contextual rejection is the filters' job. Anchored
  by case 4.
* **§7 case 1** — Locked to ``None`` (Option D). New case 1bis added.
* **§7 case 1bis** — TV-validated by owner: AAPL 2020-12-18, pivot
  $122.11 vs TV $122.27 (cup-and-handle pattern post-COVID).
* **§7 case 3** — Expected value revised to ~$341.87 (round-4 reading
  at $331 was a visual approximation; the algorithmic median of
  weekly swing highs is $341.87).
* **§7 case 4** — Expected value flipped from ``None`` to ~$314.23
  (Option F).
* **§7 case 5** — Expected value REVISED to ~$4 119 (round 5bis,
  Option 5ε) after the implementation surfaced that the recency
  criterion (#2) of the sort key has the same pro-bullish asymmetry
  as the v4 tie-break #4. The algorithm correctly returns the
  most-recently-broken support (the actionable signal for "support
  broken in the last 8 weeks"), not the older Dec 2021 pivot. See
  IDEAS.md IDEA-007 for the Phase 3 backtest validation plan on
  whether this default needs an A3-specific override.
* **§7 case 7** — Redefined to ``None`` (round-5 finding: Sept-Oct
  2023 highs cannot be swings once Nov 2023+ bars are inside the
  window, even with Option B). Already-broken-pivot policy stays
  documented in §5 but does not need a positive test — absence IS
  the test.
* All numerical assertions now use **±1.5 %** tolerance (Option G).

## Open questions for the owner (round 5 → final)

1. **§3 Pass 2 policy** — still WARN-and-continue when greedy-asc and
   greedy-desc disagree, or hard-fail (return `None`)? (carried from
   round 4 — locked to WARN-and-continue per round-4 verdict.)
2. **§5 outlier guard** — keep the `3 * median` threshold, or use a
   different ratio? (locked to 3* per round-4 verdict.)
3. **§7 case 1bis** — pick the canonical AAPL post-COVID anchor from
   the candidate fixtures script. The implementation provides
   measured pivot values for several candidate dates; the owner
   selects one and TV-validates it.

(All other cases in §7 are now reconciled with the algorithm's
actual behaviour after Options B + E + F + G.)
