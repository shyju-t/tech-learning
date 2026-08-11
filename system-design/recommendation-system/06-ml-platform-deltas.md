# 06 — ML Platform Deltas from MegaMart Search

The ML platform story is 70% identical to `../ecommerce-search-ranking/06-ml-platform-versioning.md`. Read that first. This file only covers the **deltas** specific to a recs system. If you haven't read the MegaMart file, it will read as disjointed.

---

## 6.1 What stays the same

- Model registry with manifest (weights, graph, feature schema version, training data window, code SHA, framework version, calibrator, utility weights).
- Feature store with one definition, batch + streaming paths, point-in-time correct training joins.
- Schema evolution: additive safe; breaking changes with `@v2`.
- Rollout: offline → shadow → canary (0.5%) → ramp → live. ~2-minute rollback.
- 1% feature-logging sampling for reproducibility.
- Multi-region active-active, regional model replication, global registry.

---

## 6.2 What differs — item catalog as a first-class ML input

MegaMart listings are (effectively) infinite and homogeneous; recs items are few (50K) but churn hard.

- **Item embedding freshness.** A new title with only a synopsis + trailer still needs a usable embedding in 60 min. The item-tower is small enough to recompute for all items nightly, but new items need inference at ingest time.
  - **Pipeline:** catalog-ingest → content-embedding (text encoder, image encoder, audio encoder) → join → item-tower MLP → write to embedding store.
  - Separate the catalog embeddings from the ranker model's lifecycle — catalog embeddings refresh nightly regardless of whether ranker changes.
- **Catalog as versioned.** Each catalog snapshot (daily) is a versioned artifact. Models reference `catalog_snapshot_id`. A model trained on snapshot v40 can be evaluated against snapshot v41, but long-tail catalog churn can cause feature distribution shift.
- **Item cold-start interpolation.** CF cold-start uses content embeddings projected into the CF factor space via a learned linear mapping. The mapping itself is a model artifact, versioned and registered alongside CF.

---

## 6.3 User embedding is the serving-side scale issue

In MegaMart, user features are ~100 numbers in a feature store. In recs, the user embedding is a 256-d vector that may be computed *per session* and is large at rest.

- **Computed vs. cached.** User embedding is a function of (long-term history, session-so-far, time, device). Long-term part cached; session-context part computed per request.
- **Storage.** 500M profiles × 256 × fp16 = 256 GB for long-term user embeddings. Shard across a distributed KV; replicated 3×. A few TB provisioned.
- **Refresh cadence.** Long-term user embeddings recomputed nightly or on-event (user completes a big binge → trigger update). Session-context layer computed at request time.
- **Cold user.** A profile with no long-term embedding → use a default (cold-user centroid embedding) until engagement accrues.

This is where the system differs materially in serving cost profile from search.

---

## 6.4 Training data — the implicit-label mess

Covered in detail in file 8; quick summary here because it interacts with platform:

- Labels are derived from implicit engagement (plays, completions, skips, thumbs). Labels are not "was clicked" booleans; they're graded, stochastic, and delayed (completion is known only at play-end, sometimes hours later).
- Training data pipeline must join (impression, play, completion, thumbs) events correctly per (profile, session, item) tuple. Session boundary definition is a non-trivial design choice.
- **Delayed labels mean delayed training.** You can't train on data less than ~3 hours old because play-completion events lag.
- **Multiple label types per row** → multi-task training; each head's label has its own availability window.

Platform implication: the training data pipeline is more complex than search's. Expect 10× more code and more edge cases around event-join correctness.

---

## 6.5 Offline evaluation — harder

In search, the purchased listing is a hard positive; you can do replay with IPS. In recs, the "played" title is a softer positive and the user might have played something else if it had been shown.

**Counterfactual eval:**
- IPS replay as in search, but the propensity model is trickier — impressions are gated by candidate generation AND ranker AND composition. Propensity = product of per-layer propensities, which compounds variance.
- **Slate-level counterfactuals:** you want to evaluate the *page*, not just per-item rankings. The page was produced by the old composer; the new model would produce a different page. Slate-level off-policy is an active research area; most teams end up using a bounded version that only re-orders within shelves.

**Practical answer:**
- Offline eval on re-ranking (same shelf, new order) is high-confidence.
- Offline eval on candidate-generation changes is medium-confidence — backed up by shadow serving + canary.
- Offline eval on composer changes is low-confidence — long shadow + full A/B.

Staff move: **say which offline eval you trust and which you don't.** A platform that runs the same counterfactual pipeline for composer changes and ranker changes is lying to itself.

---

## 6.6 Model versioning — per-component

Recs has more models than search:
- Two-tower (item tower + user tower).
- CF (ALS factor matrices).
- Session-seq (SASRec).
- L2 ranker.
- L3 multi-task DNN.
- Content embedder (if not borrowed from upstream).
- Plus calibrators for each head.

Each has independent release cadence and release pipeline. The registry needs to support **dependency** between models — e.g., the L3 ranker depends on a specific two-tower version (its embeddings are L3 input features). Changing the two-tower invalidates L3's training.

**Resolution:** model registry stores upstream dependencies. A two-tower refresh triggers a compatibility check: can the current L3 use the new embeddings (usually yes, small drift) or must L3 retrain (yes if the embedding space changed, e.g., dimension change or new loss function).

This adds a release-dependency graph to the platform. In MegaMart search, the graph is flat; here it's DAG-shaped.

---

## 6.7 Feature store — specific feature types

Feature types that are common in recs, less so in search:

- **Embeddings.** Stored natively as float arrays; read as batch-fetch; large. Separate storage from scalar features for cost.
- **Sequence features.** Last N interactions per profile — not a scalar. Stored as protobuf or Arrow rows; fetched with length limit.
- **Temporal features.** "Minutes since last play" computed at read-time from event-log tail, not batch.
- **Cross-profile features (household).** Requires join across profiles under same account. Special ACL.

All of these have implementations in any feature store framework; the point is they are **different** from what a purely tabular search feature store handles. Flag this to the interviewer.

---

## 6.8 Rollout specifics

- Model changes for a single component (say, refresh of SASRec): shadow 24h → canary 0.5% → ramp. Same as MegaMart.
- **Cross-component changes** (two-tower + L3 together): require *joint* shadow because changing only one degrades badly. Handled by the registry's dependency graph.
- **Catalog-embedding changes**: affect all downstream models simultaneously. Tremendous blast radius. Ship behind a flag with rollback to the prior catalog snapshot ready.

Rollback takes ~2 minutes for model flip, but if a bad catalog embedding shipped and L3 has trained against it, rollback requires rolling back L3 too. Always maintain N−1 catalog and model combination as a warm fallback.

---

## 6.9 Monitoring deltas

Added signals vs. search:
- **Per-shelf performance:** click-through, play-through by shelf type (BYW, trending, new releases). If a shelf type dies quietly, composition still produces it but ranker scores it low — silent regression.
- **Per-candidate-source recall contribution:** plays attributable to source. Weekly.
- **Filter bubble metric:** intra-profile genre diversity over rolling 30-day window.
- **New-title exposure share:** titles < 14 days old as fraction of impressions. Alert if < 10%.
- **User embedding staleness distribution:** fraction of serving requests using an embedding < 1 day old.

---

## 6.10 What to say to demonstrate Staff-level on platform deltas

- "User embedding serving is the scale concern, not item side. 256 GB of embeddings distributed, session-context layer computed per request."
- "Catalog snapshot is a versioned artifact. Model lineage includes catalog version."
- "Release dependency graph — two-tower refresh triggers an L3 compatibility check; not all upstream changes require downstream retrain."
- "Counterfactual eval is high-confidence for re-ranking, low for composer. I'd invest in slate-level off-policy but not oversell its accuracy today."
- "Joint shadow when components change together. Otherwise one half serves stale dependencies and offline numbers lie."
