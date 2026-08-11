# 04 — Ranking & Sequence Models

Ranking for recs has different objectives and different model structure from search. The biggest single thing: **the label is watch-time, not click**, and watch-time is delayed, noisy, and heavy-tailed. Everything downstream is shaped by that.

---

## 4.1 What we're predicting

Composite utility per candidate:

```
utility(item | profile, session)
  = w_click     · P(click)
  + w_play      · P(click) · P(play | click)
  + w_watch     · P(play) · E[watch-time | play]            # normalized to 0..1
  + w_complete  · P(click) · P(complete | play)
  − w_thumbs_dn · P(thumbs_down | play)
  + w_exploration · uncertainty_bonus(item | profile)
  + w_novelty   · novelty_score(item | profile's 30-day impressions)
```

Each sub-prediction is a head in a multi-task DNN. Weights are configured (not baked) and A/B-tuned against retention, not watch-time (to avoid clickbait — see §4.7).

**Why not just "predict watch-time directly":**
- Watch-time is conditioned on the user actually playing. A regression head that outputs minutes is ill-defined for items the user doesn't play. You need the conditional decomposition.
- Watch-time distributions are fat-tailed (kids shows get 10-hour binges; short comedies get 5 min). Predicting `E[watch-time]` directly without conditioning on `P(play)` trains the model to favor long-runtime bingeable content, which is not the goal.

---

## 4.2 Feature taxonomy

About ~250 features for L3, organized:

| Category | Examples | Source |
|----------|----------|--------|
| User-item compatibility | two-tower cosine, CF score, BYW similarity | CG sources (reused) |
| User profile | 30-day genre distribution, 30-day completion rate, device affinity | Feature store |
| User session | last-5 items embedded, session duration so far, day-part | Session service |
| User history sequence | last-50 interactions → transformer-encoded | On-the-fly |
| Item intrinsic | release year, runtime, genre one-hot, language, license region, MPAA | Catalog |
| Item quality | historical completion rate, 7-day trend, thumbs ratio, rating | Analytics |
| Item freshness | days-since-release, is-new-arrival, is-returning-after-break | Catalog + events |
| Item cross-features | "seen-in-household", "watched-by-friend" (if social features used) | Graph |
| Context | device class, time-of-day, day-of-week, country, is-holiday | Request |
| Candidate source metadata | which CG source produced this, rank within source | CG output |

Candidate-source-as-feature is unique to the recommendation design. Ranker learns that BYW candidates over-index on CTR (users click on "because you watched" explanations) but under-index on completion (explanatory lift without taste match). The ranker should *discount* pure-BYW candidates that the user hasn't shown signal for.

---

## 4.3 Session sequence encoder

The most important architectural detail.

```
 last-50 interactions (item_id, action_type, dwell_seconds, timestamp, ...)
        │
        ▼ (embed each interaction: item embedding + action type + time-delta)
 sequence of 50 × d vectors
        │
        ▼ (positional encoding with log-spaced time deltas — recent is more resolved)
 transformer encoder (2–4 layers, 4 heads)
        │
        ▼ (attention pool or [CLS] token)
 session vector: d-dim, plugs into the main DNN trunk
```

**Why transformer and not RNN/LSTM:**
- LSTMs have a fixed recency bias that's a pain to tune. A user with a session 2 weeks ago still matters for long-term preference; a user 5 min ago matters for immediate context. Transformers with relative positional encoding handle both.
- Inference parallelism. Batch 1500 candidates for one user and the session encoding is shared — compute once, reuse.

**Length.** N=50 is the standard. Much longer and compute grows; much shorter and you lose the long-term signal. Alternative: separate long-term aggregate embedding (user's all-time preference) + short-term sequence (last 50). Two vectors, concatenated into the trunk.

**Critical detail.** The session encoder must be robust to **sparse sessions**. A user with 3 lifetime interactions produces a sequence of 3 → pad with learned "missing" tokens and train with random session-truncation during training.

---

## 4.4 Multi-task DNN — the core architecture

```
 ┌─────────────────────────────────────┐
 │ dense features (profile + item)     │
 │ user history sequence → session enc │
 │ item content embedding              │
 │ candidate-source one-hot            │
 └──────────────┬──────────────────────┘
                │
                ▼ concat + cross features
                │
            shared trunk (MLP, 2–3 layers)
                │
   ┌────────────┼──────────────┬─────────────┬─────────────┐
   ▼            ▼              ▼             ▼             ▼
P(click)    P(play|ck)    E[watch|play]   P(complete)  P(thumbs_dn)
```

- Shared trunk regularizes. A cheap item (short, good-thumbnail) spikes P(click) but has low P(complete) — the trunk learns this and decides how much to propagate.
- Per-head loss weights tuned; watch-time head uses Huber loss (heavy tails) or binned regression.
- **Model size:** ~30–80M params. INT8 quantized for serving. GPU batched — at 500 µs/candidate batched, 1500 candidates / request takes ~25–40 ms per GPU call.

---

## 4.5 Calibration

Critical. Utility is a weighted combination of probabilities × magnitudes; if one head is miscalibrated, the combination is noise.

- **Click, play, complete, thumbs-down heads:** standard isotonic regression on held-out slice, refit daily.
- **Watch-time head:** bin watch-time by bucket (< 5 min, 5–20, 20–60, > 60), calibrate each bucket's realized mean. Watch-time is hard to calibrate directly because the distribution is multimodal (trailer-watchers vs. completers).

Monitor ECE per head daily. Rankers pass calibration test before promotion, not just NDCG.

---

## 4.6 Cold item / cold user

**Cold items:**
- Content-only features dominate (genre, cast, synopsis embedding, image embedding).
- Historical-engagement features default to category averages.
- Add an "exploration bonus" for items < 14 days old, proportional to uncertainty.

**Cold users:**
- Zero session encoder, provide a "cold" flag.
- Use device/country/time defaults heavily.
- Rely on CG sources 5, 6, 10 (trending, new, editorial).
- Separately, treat the *first 5 sessions* as a "learning mode" — more exploration, more diversity, because every interaction is high-value signal for future sessions.

---

## 4.7 Watch-time vs. retention — the central tradeoff

Training on watch-time and shipping on watch-time leads to **binge-induction**. The ranker surfaces bingeable series; users binge, feel gross, churn.

Retention is the north star, but you can't train a weekly-retention model with a 30-day lag on 500M users directly — sample is thin and slow.

How to reconcile:
1. Train per-head predictions on watch-time, completion, thumbs-down — leading indicators.
2. Composite utility weights (`w_click`, `w_watch`, `w_thumbs_dn`, etc.) get A/B-tested against **30-day retention**, not watch-time.
3. The model weights change slowly; the utility weights are where retention optimization actually happens.

This is the decomposition that separates Senior from Staff: **model predicts proxies, policy optimizes retention**. Say it out loud.

---

## 4.8 Reward hacking to watch for

Recs rankers are especially exposed to reward hacking:

- **Runtime inflation.** Ranker favors long-runtime content because watch-time is per-item higher. Mitigate with completion-rate feature (90-min movie watched to 85% beats 4-hour movie watched to 20%).
- **Autoplay boosting.** If autoplay triggers a "play," ranker learns items with autoplay-compatible previews. Mitigate: define "play" as ≥ 30 s of active view, not auto-triggered.
- **Thumbnail clickbait.** Ranker over-rewards high-CTR thumbnails. Mitigate: CTR conditional on completion, not raw CTR.
- **Content seeding.** Platform promotes its originals → historical features over-reward originals → ranker amplifies → flywheel. Mitigate: content-type (original vs. licensed) as a feature the model can't use for policy decisions (use it only as a control variate).

A Staff candidate names at least two of these unprompted.

---

## 4.9 Uncertainty estimation for exploration

Separate from reward hacking: you *want* uncertainty-driven exploration.

Cheap approaches:
- **Dropout at inference** (Monte Carlo dropout) — run N forward passes with dropout on; variance is uncertainty proxy. ~10x compute though.
- **Deep ensembles** — train 3–5 models with different seeds; disagreement is uncertainty. Expensive at training and serving.
- **Predictive variance head.** Train a head to predict variance alongside the mean. Cheaper but requires some bookkeeping.

For new items, a much simpler trick: uncertainty ∝ 1/√(n_impressions). Monotone, calibration-aware, Bayesian beta-binomial update on CTR. Works for most of the uncertainty-driven shelf exposure decisions.

---

## 4.10 Slate optimization (intra-shelf)

The ranker produces per-item utilities, but a shelf of 40 items isn't just "top 40 by utility." Two items can be individually great but pathologically similar. **Diversity is a shelf-level objective.**

- **MMR (Maximal Marginal Relevance).** Greedy: pick the highest-utility item, then pick the next-highest that also minimizes similarity to already-picked. Simple, works. O(k²) but k is small.
- **DPP (Determinantal Point Process).** Sample slates weighted by quality × diversity simultaneously. Better theoretical foundation, higher compute. Used at YouTube scale.

Either way, **diversity metric matters**. Cosine similarity on item embeddings is the default. Genre-tag Jaccard distance is cheaper and interpretable. Use both if you can afford it.

Shelf-level optimization is covered in file 5.

---

## 4.11 What to say to demonstrate Staff-level on ranking

- "Multi-task: P(click), P(play), E[watch-time], P(thumbs-down). Composite utility configured, not baked. Policy weights A/B against retention."
- "Session encoder is a transformer over last 50 interactions with relative-time positional encoding. Long-term user vector concatenated for persistence."
- "Calibration per head, daily refit. Watch-time bucketed because it's multimodal."
- "Reward hacking is real: runtime inflation, autoplay abuse, thumbnail clickbait. Features and loss encoded against them."
- "Uncertainty for exploration — beta-binomial for new items, ensemble variance for established items if budget allows."
