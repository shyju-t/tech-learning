# 05 — Integrity & Policy Layer

The file with no analog in search or recs. Feed is uniquely exposed to user-generated content with policy implications: spam, harassment, misinformation, harm, hate speech, regulated content, copyrighted material. Integrity is a system, not a feature.

The Staff signal: you treat policy as a *layered, versioned, appealable* system with its own SLO, its own model release cadence, and its own A/B harness. Not "we have a spam filter."

---

## 5.1 What we mean by "integrity"

Categories the system handles:
- **Spam** (low-quality bulk content, link farms).
- **Harassment** (targeted abuse).
- **Misinformation / disinformation** (factually wrong, especially health/election).
- **Hate speech** (group-targeted hostility).
- **Self-harm content** (suicidal ideation, eating disorders).
- **Sexual content** (over policy threshold).
- **Violent / graphic content** (over threshold).
- **CSAM** (zero tolerance, immediate removal, law enforcement notification).
- **Copyright** (DMCA, regional rights).
- **Regulated content** (firearms, medical claims, financial promotions).
- **Coordinated inauthentic behavior** (state actors, troll farms).
- **Engagement bait** (low-info high-engagement, ranker-gaming).

Each has different:
- Detection technology (rules, classifiers, embeddings, graph signals).
- Action (remove, down-rank, label, restrict to followers, demote in recommendations).
- SLA (CSAM = seconds; engagement bait = hours).
- Appeals process (creator can dispute most categories; not CSAM).

---

## 5.2 Action ladder — not just remove

A common junior framing: "if it's bad, remove it." Senior framing: "down-rank borderline content; remove violations." Staff framing:

| Action | When | Reach impact |
|--------|------|--------------|
| **Remove (immediate)** | Hard violation (CSAM, terror, doxxing) | Zero reach |
| **Remove (after review)** | Violation likely; reviewer confirms | Zero reach after review |
| **Hide from feed (don't recommend)** | Borderline; viewable on profile | Limited to direct visits |
| **Down-rank** | Quality / borderline / engagement bait | Reduced reach |
| **Label** | Misinfo / disputed; let user decide | Reach intact, context added |
| **Demote in recommendations** | Marginal-quality account; not violation | Smaller out-of-graph audience |
| **Friction** | Add "are you sure?" before share | Slows virality |
| **Followers-only** | Account-level penalty | No discovery, no out-of-graph |
| **Account suspension** | Repeat violations | Zero |

The policy ladder is a *product surface*. Each step has separate measurement and separate appeals path.

---

## 5.3 The pipeline

```
 publish event
        │
        ▼
 ┌──────────────────────────┐
 │ Sync (publish-time)       │  budget ~80 ms
 │ - hash check (CSAM, terror)│
 │ - URL blocklist             │
 │ - keyword blocklist (high-conf)│
 │ - account-trust gate        │
 └──────┬─────────────────────┘
        │
        ├─▶ if hard match: block; manual review queue
        │
        ▼ allow (with provisional flag if borderline)
 ┌──────────────────────────┐
 │ Async classifier swarm    │  runs continuously after publish
 │ - text classifiers         │
 │ - image / video classifiers│
 │ - audio (for video)        │
 │ - link-target safety       │
 │ - entity & topic           │
 │ - engagement-bait          │
 │ - misinfo (against KB)     │
 │ - coordination signals     │
 └──────┬─────────────────────┘
        │
        ▼ scores attached to post; integrity_score updated
 ┌──────────────────────────┐
 │ Action engine             │
 │ - rules engine            │
 │ - threshold tables        │
 │ - per-category actions    │
 │ - per-author trust score  │
 └──────┬─────────────────────┘
        │
        ▼ action applied (down-rank flag, hide, remove)
 ┌──────────────────────────┐
 │ Audit log + appeals queue │
 │ - reviewer adjudication   │
 │ - creator notification    │
 └──────────────────────────┘
        │
        ▼ feedback to classifiers (training labels)
```

---

## 5.4 Sync vs async — why both

**Sync** (block at publish): expensive but necessary for hard violations. Budget < 100 ms or publish proceeds with provisional flag.

**Async** (down-rank / remove after publish): catches harder cases that need fuller analysis, including:
- Image / video deep models (slow).
- Cross-account coordination (needs time to observe).
- Engagement-bait detection (sometimes confirmed by post's *response pattern*).
- Misinfo (needs comparison against KB, slow).

Hybrid: provisional limited reach during async window. A new post from an untrusted account is published but **doesn't fan-out to recommended feeds** for the first 5 min while async classifiers finish. Followers see it; non-followers don't see it in recommendations until clearance.

---

## 5.5 Policy as code, versioned

Policy = "what action to take for what classifier outputs." Treat it as code:

```yaml
policy_id: en-US-spam-v37
version: 2026-04-15
scope:
  surface: feed
  region: US
  language: en
rules:
  - if: spam_score > 0.95 AND author_trust < 0.3
    action: remove
    appeal: enabled
  - if: spam_score > 0.85
    action: down_rank
    factor: 0.3
  - if: engagement_bait_score > 0.9
    action: down_rank
    factor: 0.5
    cap_recommendations: true
```

Policies version-controlled, code-reviewed, change-managed. Rolled out via the same shadow → canary → ramp pipeline as model changes (`05-ml-platform-versioning.md` from MegaMart folder applies).

This is a Staff move. Junior candidates conflate "model" and "policy." They are distinct artifacts with distinct release cadences and distinct A/B harnesses.

---

## 5.6 Per-author trust score

A first-class artifact. Combines:
- Account age, verification status.
- Historical violation count, severity, time-decayed.
- Engagement quality (proportion of meaningful interactions).
- Reciprocal-engagement patterns (organic vs. suspicious).
- Reports against this account.

Trust score gates many policy actions. A high-trust author crossing a borderline threshold gets a label or no action; a low-trust author gets removal. Same content, different action, because action is conditioned on trust.

Trust score recomputed daily (batch) + adjusted in real-time on serious events (violation confirmed → trust drops immediately).

---

## 5.7 Appeals & review

Critical product surface. Without good appeals, false positives cause creator revolt (Twitter, YouTube, Instagram have all had public crises here).

- Every action above "down-rank" is appealable.
- Reviewer queue prioritized by (creator size, severity, dispute confidence).
- SLA: Tier-1 (large creator removal) → 4 hours human review. Tier-2 → 24 h. Tier-3 (down-rank dispute) → 7 days.
- Reviewers adjudicate; their decisions feed back as labels to classifiers.

---

## 5.8 Adversarial dynamics

Adversaries continuously adapt. Defense in depth:
- **Multiple uncorrelated classifiers** — break one and others still fire.
- **Embedding-based detection** for novel paraphrases and image variants.
- **Graph features** — coordination is detectable via graph patterns, even when content varies.
- **Behavior signals** — posting velocity, account-creation patterns, IP rotation.
- **Active learning** — surface uncertain cases to reviewers, retrain.
- **Red team** — internal team continuously attempts to bypass current detectors; surface gaps to model team.

Cycle time is 6–24 hours from new attack pattern → detection. Faster requires automated drift detection (flag sudden classifier-output shifts).

---

## 5.9 Measurement

You can't ship integrity changes without measurement.

**Online:**
- **Violation prevalence**: estimated true rate of policy-violating content shown per 10K impressions. Estimated via sampled human review (1000s/week of random impressions).
- **Action precision / recall**: of actions taken, what fraction were correct (sampled human audit).
- **Appeals overturn rate**: false-positive proxy.
- **User-report volume per surface**: complementary signal.
- **Time-to-action**: from publish to action applied.

**Offline:**
- Classifier AUC, recall@policy-threshold.
- Per-category prevalence trend.

These metrics are *guardrails on every ranker A/B*. A ranker change that improves engagement but increases violation prevalence by 10% does not ship.

---

## 5.10 Ranker × policy interaction

Policy emits down-rank scores; ranker consumes them as features. Two coupling failure modes:

- **Ranker overrides policy.** Ranker score for a borderline post is so high that the down-rank factor doesn't suppress it enough. Mitigation: hard caps, not just multiplicative factors. "Borderline content limited to 0.5% of feed regardless of L3 score."
- **Policy overrides desired engagement.** Aggressive down-rank on engagement-bait shrinks engagement metrics; ranking team pushes back. Negotiation point. Resolution: separate teams, separate metrics, executive arbitration. Don't compromise integrity for engagement quietly.

---

## 5.11 Crisis playbook

When a viral integrity incident hits:
- **Identify pattern**: hashtag, image hash, content fingerprint.
- **Add to dynamic blocklist**: rules engine deploys in minutes.
- **Re-run classifiers** with elevated thresholds on recent content for the pattern.
- **Re-evaluate already-served posts**: emit retroactive removals to fanout dispatchers; remove from timeline caches.
- **Manual reviewer surge**.
- **Comms loop**: T&S team coordinates with PR/legal.

Time to mitigate at scale: 30 min from first detection to first mitigation pushed; full mitigation 2–4 h. These are real numbers from public Meta / Twitter incident reports.

---

## 5.12 Privacy-by-design

Integrity classifiers run on user content; that's by definition privacy-sensitive.
- Don't ship classifier raw inputs to external systems.
- Use federated or on-device approaches when feasible (less common for serious classifiers).
- Audit log classifier decisions but minimize PII in logs.
- Right-to-erasure cascades through classifier training data.

---

## 5.13 What to say to demonstrate Staff-level on integrity

- "Action ladder, not binary remove. Each rung has SLA, measurement, appeals."
- "Policy is code, versioned, A/B-tested independently from models."
- "Per-author trust score gates actions — same content, different decision based on author."
- "Sync vs async: hard violations block at publish; harder cases analyzed async; provisional limited reach during async window."
- "Integrity guardrails on every ranker A/B. Engagement wins that worsen violation prevalence don't ship."
- "Defense in depth — multiple uncorrelated detectors, graph features, active learning, red team. Cycle from new attack to mitigation: hours, not weeks."
