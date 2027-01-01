---
name: feature-contract
description: Turn a product idea into a compact implementation and acceptance contract. Use before building an MVP, fullstack feature, integration, or user workflow with unclear boundaries or failure behavior.
---

# Feature contract

1. Define the user, trigger, intended outcome and first complete scenario. Inspect the existing product and conventions when available. Record explicit constraints and exclusions as testable boundaries.
2. Specify observable behavior for the main path and relevant empty, error, retry and permission states. Capture data and API boundaries, persistence and compatibility only where they affect the scenario. Do not choose a stack prematurely when the decision depends on requirements.
3. Write acceptance criteria as starting state, user action and observable result. Associate each important criterion with the appropriate unit, integration, end-to-end or manual check. Split larger features into independently usable or verifiable increments.
4. Resolve reversible details with stated assumptions. Surface decisions that change scope or data behavior and explain the consequence. Keep the output compact enough to review alongside the implementation.

Return user outcome, scope, behavior, acceptance criteria and open decisions. For CSV import, include what a repeat upload does, how invalid rows are reported, and what is retained for audit.
