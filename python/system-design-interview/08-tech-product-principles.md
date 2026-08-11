# 08 — MediBook's Tech and Product Principles

HR's brief said: *"Please take some time to prepare and familiarize yourself with our Tech and Product principles."*

That document isn't pasted into the brief, so this file is *inferred* from MediBook's publicly-known posture (their engineering blog, careers page, public talks, hiring materials). Where I'm inferring, I flag it.

The point: reference these naturally in your trade-off discussions. *"This fits MediBook's emphasis on reliability — healthcare context demands graceful degradation, not creative failure modes."*

---

## Inferred core principles

Based on MediBook's public material:

### 1. Customer focus (patient + doctor)

MediBook is a *two-sided platform* — patients book, doctors host. Both are customers. Tech decisions must serve both. A feature that makes the AI chat better for patients but degrades the doctor experience is a non-starter.

**How to reference**: when discussing escalation, mention both sides — *"From the patient side, escalation needs to feel seamless; from the doctor side, we don't want to flood them with low-quality flags."*

### 2. Reliability over cleverness

Healthcare can't afford "move fast and break things." A failed booking, a wrong AI response, a downtime during flu season — all have real impact on real patients. MediBook's culture trends conservative on changes; reliability is a P0 concern.

**How to reference**: when designing failure modes, lean toward graceful degradation. *"If the LLM provider is down, we degrade to a 'connect me with a doctor' button — never serve broken output to a worried patient."*

### 3. Data privacy as a design driver

European healthcare = GDPR + national health data laws + sector-specific certifications (HDS in France). Privacy isn't compliance; it's a feature.

**How to reference**: bring up GDPR, HDS, data residency naturally during design. Don't treat them as edge cases — they shape the architecture.

### 4. Pragmatic innovation

MediBook ships AI features but doesn't chase hype. The team is interested in *measurable user value*, not the latest paper. New architectures earn their place through evaluation, not novelty.

**How to reference**: when discussing model choices, defend with *measured behavior*. *"I'd start with Anthropic for safety — they've shown the lowest hallucination rate in healthcare benchmarks. If we found something better in offline eval, we'd consider switching, but only with evidence."*

### 5. Cross-functional collaboration

The role expects fluent collaboration with PMs, clinicians, designers. Engineers don't operate in isolation; they design with clinical input from day one.

**How to reference**: in conversations about content, eval, and edge cases, mention *who else is in the loop*. *"The clinical team owns the reference dataset. Engineering builds the pipeline; clinicians label."*

### 6. European-first, but operating at scale

MediBook is a European company at scale (FR + DE + IT primary). Multi-language, multi-regulation, GDPR-native. Different from a US company adapting to EU regs.

**How to reference**: when discussing rollout, geography, or vendor choice, lead with the EU lens. *"For LLM provider: EU-hosted endpoint required; Anthropic and OpenAI both offer this; Mistral is EU-native and a strong third option."*

### 7. Quality through evaluation

For AI specifically, MediBook is likely conservative on rolling out user-facing AI features — measured eval pipelines, clinical review, sampled grading. The infrastructure for evaluation is itself a product investment.

**How to reference**: discuss the eval pipeline as a first-class architectural component, not an afterthought.

---

## MediBook-specific terminology

These show you've researched:

- **HDS (Hébergeur de Données de Santé)**: French health data hosting certification. Required for storing French patient data. Mention specifically when discussing infrastructure provider choice in France.

- **CNIL (Commission Nationale de l'Informatique et des Libertés)**: French data protection authority. Equivalent of UK ICO. They issue GDPR fines and require breach notifications within 72h. Mention during incident response discussion.

- **DPA (Data Processing Agreement)**: legal contract between data controller (MediBook) and processor (LLM provider). Required by GDPR Art. 28. Specifies how data can be used.

- **DPIA (Data Protection Impact Assessment)**: required for high-risk processing. Healthcare AI definitely qualifies. Mention as a launch prerequisite.

- **Sous-traitant**: French term for processor. Sub-processors are processors used by your processor. Each must be approved.

- **HDS-certified cloud**: AWS regions, OVH, Scaleway have HDS certification. Other cloud providers don't, which limits where French data can live.

---

## Specific topics where MediBook's posture matters

### Build vs Buy

MediBook historically builds its core infrastructure. For peripheral services, buys where mature. For AI specifically: likely uses managed LLM providers but builds the orchestration layer.

**Position**: *"I'd build the orchestrator core — privacy and clinical requirements are specific. Use managed services for general infra: LLM via Anthropic API, vector DB managed if possible."*

### Open source vs proprietary

MediBook uses open-source heavily where appropriate. For LLM serving, may have a preference for being able to run on-premise (open weight models) for sensitive cases.

**Position**: *"Primary: managed providers. Fallback: self-hosted Mistral or Llama on EU GPUs — gives us a degraded but functional mode if providers are down or for sensitivities we don't want to send out."*

### European cloud vs hyperscaler

MediBook uses AWS (mostly), with some workloads on European cloud (OVH, Scaleway). Increasing pressure toward sovereign cloud for regulated data.

**Position**: *"For infrastructure: AWS for general workloads — they have HDS certification on EU regions, which solves the data residency question. For especially sensitive data, possibly OVH or Scaleway for full European sovereignty. But for an MVP, AWS-EU is the right move."*

### Speed of iteration

MediBook ships, but with checks. Not a "move fast, break things" culture; not a "year-long planning" culture either. Roughly: weekly feature releases for non-critical; monthly for critical paths.

**Position**: when discussing rollout, mention canary deploys, feature flags, A/B testing. *"For a new prompt version, I'd use a 1% canary, monitor safety metrics, ramp over 1-2 weeks."*

### Doctor empowerment vs patient empowerment

MediBook serves both. A feature that lets patients do more (book appointments, get info) is great unless it disrupts doctors (over-booking, panicked patients calling about benign symptoms).

**Position**: when discussing the AI chat: *"Escalation to doctors needs to be quality-controlled — we don't want to flag every benign symptom. The pre-filter is biased toward urgent for safety, but we have a downstream triage for non-urgent flags so doctors aren't overwhelmed."*

---

## How to weave these into the interview

Don't recite the principles. Drop them as one-liners in trade-off discussions:

### During requirement gathering
> *"For data residency — MediBook operates in France first, so French user data should stay in France for HDS. That'll affect provider choice."*

### During high-level design
> *"I'm leaning conservative on the safety pre-filter — false positives are annoying but false negatives could be catastrophic. Healthcare context."*

### During deep dive
> *"For the LLM provider question — Anthropic is my primary. They have an EU-hosted endpoint, signed DPA, zero-retention option, and have shown strong safety performance in clinical benchmarks. Aligns with MediBook's healthcare-first posture."*

### During scale & security
> *"For audit logging — 7 years aligns with French health data retention requirements. HDS-certified storage. CNIL notification within 72h on any incident."*

### During Q&A
> *"How does the team think about the trade-off between AI helpfulness and doctor workload? When you push an AI feature, who's the primary voice in the trade-off — engineering, clinical, product?"*

---

## What to avoid

### Don't recite the principles as a list

> *"MediBook has 7 principles: customer focus, reliability, privacy..."*

That's robotic. Embed them in your reasoning.

### Don't pretend to know the document

If asked *"have you read our Tech and Product principles?"* — honesty wins. *"I've researched what's public; I'd love to see the formal doc."*

### Don't over-French it

You're not French (probably). Mentioning a few French regulatory terms shows research. Using French throughout sounds forced.

### Don't disparage US tech companies

MediBook competes with US tech in some markets. Avoid statements like *"unlike US companies who don't care about privacy..."* — keep it positive about MediBook's specific approach.

---

## Quick reference card

For mental rehearsal — what to weave in where:

| Conversation moment | Principle to reference |
|---------------------|------------------------|
| Provider choice | Privacy + reliability |
| Data residency | EU-first, HDS |
| Failure modes | Reliability over cleverness |
| Escalation design | Customer focus (patient + doctor) |
| Eval pipeline | Pragmatic innovation |
| Multi-language | European-first |
| Audit/retention | Privacy as design driver |
| Build vs buy | Pragmatic — build what's specific |
| Rollout | Quality through evaluation, careful ramps |
| Doctor escalation flow | Two-sided platform (don't flood doctors) |

---

## Interview-ready checklist

- [ ] You know the 7 inferred principles.
- [ ] You can drop each naturally in a trade-off discussion.
- [ ] You know HDS, CNIL, DPIA, DPA, sous-traitant.
- [ ] You don't recite the principles as a list.
- [ ] You can describe MediBook's posture on build/buy, open-source, hyperscalers.
- [ ] You can articulate the two-sided platform tension (patient vs doctor).

---

**Next up:** [`09-q-and-a-about-medibook.md`](09-q-and-a-about-medibook.md) — questions to ask.
