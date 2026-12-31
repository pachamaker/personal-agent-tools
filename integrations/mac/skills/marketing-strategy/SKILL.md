---
name: marketing-strategy
description: Prepare evidence-based product promotion, positioning and a concrete campaign when the user asks for a marketing strategy, launch messaging or customer acquisition for a product. Use existing Codex tools; no separate API setup.
---

# Marketing Strategy

Turn product evidence into one executable acquisition experiment and publication-ready copy. Adapted from the research → strategy → campaign → copy sequence of CrewAI Marketing Strategy; execute directly in Codex, without CrewAI, Serper, API keys or a simulated agent team.

## Establish the brief

Use the user's product, audience, language, date and goal. Read supplied product materials and relevant project instructions. If missing, propose an audience and date, label them as assumptions and continue. Ask at most one material question with a first useful result. Do not substitute a broad strategy for an explicitly requested deliverable.

## Research and positioning

Use available browser/search tools and primary product sources to verify changing claims. Compare the product with one or two direct alternatives when that changes the positioning. Link sources near claims and record verification dates. Stop when there is enough evidence to choose one test; usually product documentation and two relevant public pages suffice.

Separate observed facts, inferences, hypotheses and unknowns. A vendor page supports what the vendor claims, not verified runtime performance. Conflicting prices, platform support or availability remain unresolved until the owning source is checked; omit unresolved claims from campaign copy. Never infer live availability from local code. If browsing fails, complete a clearly provisional draft from available evidence without fabricated citations.

Choose a narrow audience, its concrete trigger/problem, the product benefit and a credible reason to try. Do not invent testimonials, customer counts, proven conversion, medical benefits or superiority. Explain the tradeoff against alternatives, including where they are stronger.

## Produce one campaign

Compare plausible channels briefly and select one based on audience fit, reach/access and effort. Mark unverified channel access or rules. Do not imply permission to post, send messages, spend money or modify external accounts.

Return a dated artifact for the named audience with:
- a compact evidence table, unresolved constraints and one positioning statement;
- one campaign: audience, message, offer, channel and call to action;
- ready-to-use copy in the audience's language, with truthful maker disclosure when relevant;
- a metric with denominator, measurement source, observation window and a proposed continue/change threshold;
- one action taking at most 30 minutes that produces an artifact.

Use a manual MVP before recurring automation. Distinguish draft, publication and observed results. If analytics are absent, use a measurable feedback test; do not claim installs or purchases can be attributed to a post. Thresholds are proposed decision rules, not forecasts or industry benchmarks. Classify the decision as reversible or irreversible. Match detail to the request; avoid generating an entire marketing system.

## Example request

«Используй $marketing-strategy для приложения: выбери один сегмент и канал, проверь публичные обещания и подготовь текст первого теста. Без публикации и отдельных API».

## Provenance

Workflow reference: https://github.com/crewAIInc/crewAI-examples/tree/main/crews/marketing_strategy . This skill is a new concise instruction set, not a copy of the project's source or its dependencies.
