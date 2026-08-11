# 06 — ML Platform & Model Versioning

The infrastructure layer that lets a team of ten ship model changes every month without taking the site down. Versioning here is not "save `model_v2.pkl`" — it's the contract between training, evaluation, and serving that makes reproducibility a mechanical property rather than a hope.

**The reproducibility test:** can you reproduce the exact model serving production at any past timestamp, bit-identically? If the answer is anything less than yes, the stack below is broken.

**Prerequisites:** acronym glossary in `00-foundations-and-glossary.md` (DAG = directed acyclic graph; ONNX = Open Neural Network Exchange; PSI = Population Stability Index; ECE = Expected Calibration Error). Model-family map in `11-models-landscape.md`.

---

## 6.1 What has to be versioned

Everything that influences an online score. Enumerate them:

1. **Model weights.** The .pt / .onnx / .lgbm binary.
2. **Model architecture / graph.** Serialized computation graph.
3. **Feature schema.** Ordered list of input features, their dtypes, their derivations.
4. **Feature transformation code.** Normalization, bucketing, vocabulary encoders. **This is the silent killer.**
5. **Training data snapshot / window.** Start/end timestamps, sampling strategy, filter version.
6. **Training code commit.** Git SHA.
7. **Framework versions.** PyTorch 2.2.1, LightGBM 4.3.0. Upgrades have shipped silent numeric drift before.
8. **Calibration function.** Refit daily, needs its own version too.
9. **Utility weights config.** `w_click`, `w_buy`, etc. (see `05-ranking-ml-model.md`).

Each gets a version string. The serving model's identity is a tuple of all of these. Anything less and your incident postmortem ends at "we don't know which version regressed."

---

## 6.2 The model registry

A model in the registry is not a file. It's a manifest:

```yaml
model_id: ranking_l3
version: 2026-04-18.v3
status: canary  # shadow | canary | live | retired
owner: ranking-team@megamart
created: 2026-04-18T14:22Z

artifacts:
  weights_uri: s3://megamart-models/ranking_l3/2026-04-18.v3/model.onnx
  graph_uri:   s3://megamart-models/ranking_l3/2026-04-18.v3/graph.pb
  calibrator_uri: s3://megamart-models/ranking_l3/2026-04-18.v3/calibrator_isotonic.json

lineage:
  training_code_sha: a1b2c3d4
  training_data_window: [2026-03-17, 2026-04-14]  # 28 days
  training_data_partition: prod-search-logs-v7
  framework: pytorch==2.2.1, onnxruntime==1.17.3

feature_schema_id: ranking_l3_features@v14
feature_transform_code_sha: e5f6g7h8

offline_metrics:
  ndcg_at_10: 0.4832
  auc_click: 0.751
  auc_purchase: 0.683
  ece_click: 0.011
  fairness_gini: 0.42

rollout:
  shadow_traffic: 5%        # serve but don't return
  canary_traffic: 0.5%      # serve and return, very small
  ramp_stages: [1, 5, 25, 50, 100]
  baseline_version: 2026-04-11.v2
```

A deployment is "promote model_id=ranking_l3 to version=2026-04-18.v3 at stage=canary". The serving fleet polls the registry and hot-loads.

**Why this matters for interviews:** you can describe rollback as "registry flip to previous manifest, takes 90 seconds fleet-wide." That's a Staff answer.

---

## 6.3 Feature store — the forgotten half

The dirtiest failure mode in ML systems is **train-serve skew**: a feature computed one way in batch training and another way online. Model looks great offline, flops in A/B. You must have a feature store that guarantees parity.

### Two planes, one definition

```
                ┌───────────────────────────┐
                │  Feature definitions (DSL)│  SQL-ish or Python
                │  "seller_7d_ctr =         │
                │   sum(clicks)/sum(imps)"  │
                └───────┬───────────────────┘
                        │ compiled
         ┌──────────────┴────────────────────┐
         ▼                                   ▼
  ┌─────────────┐                     ┌───────────────┐
  │  Batch      │                     │   Streaming   │
  │  (Spark)    │                     │  (Flink)      │
  │  daily      │                     │  realtime     │
  │  → lake     │                     │  → KV store   │
  └─────┬───────┘                     └──────┬────────┘
        │                                    │
        ▼                                    ▼
    training                              serving
  (point-in-time                       (< 10 ms lookup
   correct joins)                       per listing batch)
```

**Point-in-time correctness** at training is non-negotiable: if today you compute "seller_7d_ctr", training on a 30-day-old row must see the value as of that row's timestamp, not today. Otherwise you leak the future into features and offline metrics lie. This is where most in-house feature stores fail.

### Feature schema versioning

Each feature has:
- A logical name (`seller_7d_ctr`).
- A version (`v3` — changed from 7-day to 7-day-decay-weighted).
- A dtype + domain (float, bucketed 0–100 percentile).
- A default/null value.
- Lineage (inputs, owner).

Model manifests reference features by `name@version`. Adding a feature is a new version of the schema. Removing is a *deprecation cycle* — mark deprecated, watch who uses it, retire after 2 releases.

---

## 6.4 The release pipeline — shadow → canary → ramp → live

The heart of the robustness story.

### Stage 0: Offline

- Train on frozen 28-day window.
- Evaluate on **held-out last-day slice** (temporal split, not random — random leaks future info).
- Metrics: NDCG@10, AUC per head, ECE, per-segment (head/torso/tail, per category, per site, cold-start).
- **Counterfactual replay:** score old logged search sessions with the new model; compute what the SERP *would* have been; estimate online impact via **inverse propensity scoring** on purchase labels. Not perfect, but catches large regressions cheap.

Gate: if offline NDCG@10 regresses vs. baseline, do not promote. If any per-segment NDCG regresses > 1%, investigate before promoting.

### Stage 1: Shadow

- New model scores live traffic but its output is **not returned**.
- Log both scores and diff the rankings: jaccard@10, kendall tau between old and new top-10.
- Monitor:
  - Score distribution (mean, std, percentiles).
  - Calibration vs. realized labels lagged by 1–2 days.
  - Latency (ensure GPU can handle the new graph at load).
  - Feature coverage — are all features present in the serving feature store for this model's schema?

Duration: 24–72 hours. Bugs found at shadow: feature staleness, calibration drift, latency regressions, memory leaks, NaN propagation on unseen categorical values.

### Stage 2: Canary

- Redirect 0.5% of traffic to new model, served for real.
- Metrics: same as A/B but with smaller sample size. Goal is **detecting disasters**, not proving wins.
- Auto-abort triggers (hard-wired, no human in loop):
  - Latency P95 regression > 20%.
  - 5xx error rate > 2× baseline.
  - Session-level CTR drop > 5% with p < 0.01.
  - Revenue/GMB drop > 3% with p < 0.01.
- Duration: 24 hours minimum.

Canary catches what shadow can't: real buyer behavior on real SERPs. Shadow sees scoring errors; canary sees *ranking* errors.

### Stage 3: Ramp

- Gradual ramp: 1% → 5% → 25% → 50% → 100% with 24–48 hours at each step.
- This is effectively the A/B test (see `07-experimentation.md`).
- Cohort-consistent assignment: a user sees the same variant across sessions for the duration. Otherwise individual behavior looks noisy and you lose statistical power.

### Stage 4: Live / Retire

- Model is 100% live. Previous version stays warm in the registry for 7 days (rollback window).
- After 7 days, previous version is archived (kept forever in cold storage for audit), unloaded from GPU memory.

### Rollback

- Manual or automated trigger → registry manifest flip.
- Canary loader on serving nodes polls registry every 30 s; hot-loads previous version.
- Full fleet rollback: ~2 minutes P95.
- **This is the single most important number in your incident response.** An interviewer who has run ML in prod will ask for this.

---

## 6.5 Schema evolution — the real hard problem

Models need new features. New features break old models. Here's how you don't paint yourself into a corner.

### Additive changes (easy)

- Add a feature to the schema.
- Default value is defined for backwards compat.
- Old models don't reference it → unaffected.
- Feature pipeline starts producing it; wait for backfill window (e.g., 28 days) before using in training.

### Breaking changes (hard)

- Change the semantics of `seller_7d_ctr` from simple ratio to decay-weighted.
- **Do not mutate in place.** Publish as `seller_7d_ctr@v2`. Both versions served in parallel for the deprecation window.
- Old models use v1, new models use v2. Feature pipeline computes both.
- After all models are on v2 and v1 usage drops to zero, retire v1.

### Feature transform code

Normalization code is not metadata — it's *code* that runs in both training and serving. Version it, pin the commit SHA in the model manifest, and **run the same code path in both environments.** The cleanest way: compile feature transforms to a shared library (e.g., protobuf + generated Python and C++ stubs) loaded by both the training Spark job and the serving process.

If training uses `sklearn.StandardScaler` and serving uses hand-written C++ normalization, you will eventually ship a regression you cannot explain offline.

---

## 6.6 A/B test integration with versioning

This is where a lot of platforms get tangled. Keep it clean:

- **Variant definition is (model_id, version, utility_weights_config).**
- Experiment assignment happens at Query Service entry.
- Variant ID is passed *down the stack as a request header*: retrieval, L2, L3, blender all read it.
- Each stage selects its own version per variant. Example: an experiment testing a new L3 model only changes the L3 binding; retrieval and L2 are constant across variants.
- Impression logs record (variant_id, model_ids_used, feature_schema_versions) so offline analysis can group correctly.

This lets you run 20 experiments concurrently — each binds a subset of layers. A "new L3 + new utility weights" experiment is one variant; two independent experiments (new L3 alone, new weights alone) are three variants.

---

## 6.7 Monitoring in production

Per model version, continuously:

**Input health:**
- Feature coverage (fraction non-null per feature per minute).
- Feature distribution drift vs. training (PSI — Population Stability Index, weekly).
- Request rate, request mix (segment breakdown).

**Model health:**
- Latency P50/P95/P99 per version.
- Score distribution (mean, std, histogram) per version.
- Score calibration — compare predicted P(click) bucket vs. realized CTR lagged by hours to days.
- GPU/CPU utilization, OOM events, NaN rate.

**Downstream health:**
- Top-10 jaccard vs. previous version — large jumps mean model behavior changed.
- Per-segment metrics (new listings, cold users) — regression in one segment often hides behind global metrics.
- Seller-exposure distribution — alert on Gini change > 0.03 week-over-week.

Dashboards with versioning built in — so when an engineer opens the latency dashboard, they see "v3 deployed here" as an overlay. Without that, postmortems take twice as long.

---

## 6.8 Reproducibility in practice

If someone asks "why did the SERP show listing X at position 3 yesterday," you must be able to:

1. Look up the impression record → get variant_id, model_versions, feature_schema_version, request_id.
2. Look up the model from the registry by version.
3. Hydrate the exact feature values logged for that impression.
4. Rerun the forward pass → produce the same score.

Implementation:
- Log, on each impression, the **feature vector actually used** (sampled, e.g., 1% of impressions to keep storage sane). This makes L3 scoring reproducible bit-for-bit.
- Full reproducibility for all impressions is prohibitively expensive; 1% sampled is the industry norm.

This reproducibility requirement is what forces discipline upstream. Without it you cannot debug, and without debuggability you cannot operate a team of >5 people on the ranker.

---

## 6.9 Multi-region considerations

- Model artifacts stored in region-local S3/GCS buckets, cross-region replicated.
- Registry is a global service with eventual consistency — variant assignments are regional-sticky to avoid cross-region race conditions during rollouts.
- Experiment hashing must be deterministic across regions (user_id → variant assignment must be the same in US and EU for cohort consistency).

---

## 6.10 What to say to demonstrate Staff-level on ML platform

- "Serving and training share one feature definition library; that's the train-serve skew guarantee."
- "Rollback takes ~2 minutes. I'd hardwire automatic rollback on GMB drop > 3% during canary."
- "Feature versioning is additive; breaking changes get a new suffix and a deprecation cycle."
- "1% of impressions log their full feature vector — that's how I debug a bad SERP a week later."
- "Every model in the registry is reproducible from (data window, code SHA, framework version, feature schema version). If we can't reproduce it, we don't ship it."
