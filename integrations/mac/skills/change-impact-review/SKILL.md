---
name: change-impact-review
description: Trace the effect of changes across consumers and system boundaries. Use for PRs, API and event contracts, schema changes, migrations, feature removal, and changes to MCP tools or shared components.
---

# Change impact review

1. Establish the base and proposed revision, the requested scope, and which repositories or environments are accessible. Describe the changed behavior and contract, including defaults, missing values, errors and side effects when relevant.
2. Read the diff and trace definitions, call sites, configuration and indirect consumers such as generated clients, events, scheduled jobs and flags. Use code references for each confirmed path. Record the scope of searches with no results. Distinguish static dependency evidence from observed runtime use.
3. For each affected consumer, state the trigger, before and after behavior, compatibility risk and evidence. Consider persisted data and mixed versions during migration or rollout where relevant. Mark an inaccessible consumer or unknown runtime state as unverified.
4. Rank actionable findings by consequence and likelihood. Give the smallest check or mitigation that resolves each material risk. Draft PR comments with exact locations when requested.

Return a short verdict, a consumer/evidence table, coverage gaps and next actions. If the scope is diff-only, keep downstream claims conditional.
