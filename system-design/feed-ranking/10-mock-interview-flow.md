# 10 — Mock Interview Flow (60 minutes)

60-minute Staff interview script. "Design the home feed for LinkedIn / Twitter / Instagram."

---

## Minute 0–5: Framing

- Restate: which platform they want; anchor.
- Clarify: feed type (algorithmic + chronological), latency (400 ms first paint), scale (1B MAU, 10K posts/sec, 1.6M global QPS).
- North-star retention; meaningful interactions; integrity guardrails; well-being.
- Non-goals: DMs, notifications, ad auction internals, content storage, policy adjudication.
- Hard constraints: real-time freshness, chronological mandatory, takedowns, per-region legal.

**Key signal**: in minute 3, you have written **two scale numbers**: read QPS *and* write fan-out. If you only have read, you've signaled junior.

---

## Minute 5–15: Architecture — both paths

- Draw read AND write. Write path explicit on the board.
- Fan-out dispatcher mentioned. Hybrid.
- Integrity sync vs async described.
- Candidate categories (in-graph, out-of-graph, ads, notifications).
- L2/L3 ranker. Blender with budget allocation.
- Per-component SLOs.

**Likely interruption**: "What's the celebrity problem?" → cue file 3.

---

## Minute 15–25: Fan-out deep dive

- Push vs. pull vs. hybrid. Math on celebrity write amplification.
- Per-author push/pull threshold based on expected write load.
- Celebrity cache; reader fetches small parallel.
- Timeline cache schema, sharding, hot-key handling.
- Edge cases: new follow backfill, unfollow lazy filter, account deletion scrub, takedown propagation.

**Likely interruption**: "What if your fanout queue backs up?" → file 9.2.

---

## Minute 25–35: Ranking + integrity

Two for the price of one — they interleave.

- Multi-task DNN; downside-weighted (hide/report heavy).
- Engagement velocity features in real-time; ranker uses them; new posts surface fast.
- Integrity as layered: hard filter, down-rank feature, hard cap, per-author limit.
- Integrity action ladder (remove, label, down-rank, friction, suspend).
- Trust score per author; same content different action.
- Adversarial defense: classifiers, graph features, behavior signals, red team.

**Signal**: integrity is not "filter spam." It's a layered, versioned, appealable system with its own SLO.

**Likely interruption**: "How do you A/B integrity changes?" → file 7.4.

---

## Minute 35–43: ML platform & experimentation

Reference prior folders' material; highlight feed deltas.

- Real-time features: Flink + low-latency KV, < 30 s lag SLO.
- Three feature freshness tiers, each with training-time hydration respecting freshness.
- Daily retrain with warm-start. Online learning only for small auxiliary models.
- Policy as separate version stream from rankers.
- **Network interference is the default** — cluster-based assignment for ranker A/Bs.
- Long-horizon (90-day), chronological + baseline holdouts permanent.
- Trigger-gating; survey labels for evaluation.

**Likely interruption**: "What experiments do you wish you could run but can't?" Network propagation experiments at full rigor.

---

## Minute 43–50: Data, labels, scale

- Rich negatives — hide, report, unfollow as gold signals.
- Meaningful-interaction composite calibrated against survey.
- Engagement-bait detection with active learning.
- Position bias on infinite scroll — propensity per (page, position).
- Storage / compute tiering — feed serving is the cost line; quantization and tiering as Staff concerns.

---

## Minute 50–57: Curveball

Pick one from §9. 3-min response. Most likely:
- Ad density vs. engagement (revenue tension — Staff handles).
- Engagement-bait detection (system + classifier + policy + red-team).
- Reshare loops / coordination.

---

## Minute 57–60: Wrap

> "Three things I'd double-click on if I had more time: the network-cluster assignment infrastructure for experiments (we under-invest there at most companies), the policy-versus-model versioning split (most teams conflate them), and the survey-based well-being calibration loop (most teams skip it because the signal is sparse). I'd also push back on 'replace the ranker with a single LLM.' Latency, cost, and reproducibility aren't there yet for a 1.6M QPS surface; I'd start with LLMs for content quality scoring and engagement-bait labeling, not for the main ranker."

---

## Grading rubric

| Dimension | Weak | Strong |
|-----------|------|--------|
| Framing | One scale number | Both read and write quantified |
| Architecture | Single read flow | Read AND write paths drawn |
| Fan-out | "Hybrid" hand-wave | Threshold logic, celebrity cache, edge cases |
| Ranking | "Predict P(click)" | Multi-task with downside, real-time velocity, integrity-as-feature |
| Integrity | "Spam filter" | Layered ladder, policy-versioned, appeals, adversarial defense |
| ML platform | Generic | Real-time freshness tiers, policy/model split |
| Experimentation | "A/B" | Network-cluster assignment, long-horizon, chronological holdout |
| Data | "Use clicks" | Rich negatives, meaningful-interaction, survey calibration |
| Tradeoffs | Agrees | Quantifies + pushes back; ad-density curve cited |
| Ops | "Monitor" | Specific SLOs per layer, real-time-features-down playbook |

7+/10 strong = Staff. Drill weak rows.

---

## Self-practice

1. Recite both walkthroughs (write-path, read-path) without notes.
2. Defend hybrid fanout vs. naive push if interviewer pushes back.
3. Pick a curveball; 3-min response.
4. Mock with peer; have them push on integrity tradeoffs and ad density.
