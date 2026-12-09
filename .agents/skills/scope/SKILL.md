---
name: scope
description: "Turn an idea into milestone-sized prototype tickets with lightweight acceptance criteria and publish them to the configured tracker."
disable-model-invocation: true
---

<!-- Adapted from Matt Pocock's skills 1.3.2 (MIT, see LICENSE-mattpocock-skills) for hackathon prototyping: one fast clarification round with sensible defaults, and coarser milestone-sized tickets with lightweight smoke/demo criteria. -->

# Scope

Scope writes the intent down: every ticket it publishes carries lightweight acceptance criteria that `verify` can check and `close` can tick. Call the Skill tool with `principles` first.

## 1. Clarify the intent in one fast round

Ask **one focused round** of numbered questions covering only blocking unknowns: the goal, the demoable output, the data/stack, and any hard constraints. Pick sensible prototype defaults for everything else and state them briefly.

Format the round like so:

```
❓ **Q1** - **<question title>**: <concise question with options if helpful>

➡️ <your recommended answer / prototype default>

---

❓ **Q2** - **<question title>**: <concise question>

➡️ <your recommended answer / prototype default>
```

Word each question so "yes" accepts your recommended answer.

Finding _facts_ is your job, never the user's. Look up what is already in the repo or environment yourself (or dispatch a sub-agent if needed) instead of asking the user.

Move to Step 2 as soon as the user answers or confirms the defaults.

## 2. Cut the work into tickets

The issue tracker should have been provided to you. If not, tell the user to run `/setup-agent-harness`.

### 2.1 Gather context

Work from whatever is already in the conversation context. If the user passes a reference (a spec path, an issue number or URL) as an argument, fetch it and read its full body and comments.

### 2.2 Explore the codebase (optional)

If you have not already explored the codebase, do so to understand the current state of the code. Ticket titles and descriptions should use the knowledge base's terms, and respect the decisions on its pages in the area you're touching (`docs/agents/domain.md`).

### 2.3 Draft prototype tickets

Break the work into **milestone-sized prototype tickets**.

<prototype-ticket-rules>

- Group related work into coarse-grained milestone tickets (e.g. "working data pipeline + baseline model", "interactive demo UI") to keep ticket overhead low
- Split tickets mainly along parallel workstreams (so teammates can work concurrently without colliding) or hard sequential dependencies
- Each ticket delivers a demoable prototype piece
- Give each ticket **1–3 lightweight acceptance criteria**: concrete smoke or demo checks (script runs end-to-end, produces expected plot/metric/UI) that `verify` can confirm quickly

</prototype-ticket-rules>

Give each ticket its **blocking edges**: the other tickets that must complete before it can start. A ticket with no blockers can start immediately.

### 2.4 Confirm the breakdown

Present the proposed breakdown as a numbered list. For each ticket, show:

- **Title**: short descriptive name
- **Blocked by**: which other tickets (if any) must complete first
- **What it delivers**: the end-to-end behaviour this ticket makes work
- **Acceptance criteria**: 1–3 smoke or demo checks that prove it

Ask the user for a quick go-ahead (or any merges/splits/edge tweaks) before publishing.

### 2.5 Publish the tickets to the configured tracker

Publish the approved tickets. **How** depends on the tracker `/setup-agent-harness` configured; the tickets are the same either way, only the shape of the blocking edges changes:

- **Local files** → write one file per ticket under `.scratch/<feature-slug>/issues/<NN>-<slug>.md`, numbered from `01` in dependency order (blockers first). Each file's "Blocked by" lists the numbers/titles it depends on. Use the per-ticket file template below: one ticket per file, never a single combined file.
- **A real issue tracker (GitHub, Linear, …)** → publish one issue per ticket in dependency order (blockers first) so each ticket's blocking edges can reference real identifiers. Use the platform's native blocking relationship where it has one; otherwise set each ticket's "Blocked by" to the blocking issues. If the source was an existing issue, make each ticket its sub-issue (tracker doc's operation).

Work the **frontier**: any ticket whose blockers are all done. For a purely linear chain that means top to bottom.

Do NOT close or modify any parent issue.

<local-ticket-template>

# <NN>: <Ticket title>

**What to build:** the end-to-end behaviour this ticket makes work, from the user's perspective, not a layer-by-layer implementation list.

**Blocked by:** the numbers/titles of the tickets that gate this one, or "None (can start immediately)".

- [ ] Acceptance criterion 1
- [ ] Acceptance criterion 2

</local-ticket-template>

<issue-template>

## Parent

A reference to the parent issue on the tracker (if the source was an existing issue, otherwise omit this section).

## What to build

The end-to-end behaviour this ticket makes work, from the user's perspective, not layer-by-layer implementation.

## Acceptance criteria

- [ ] Criterion 1
- [ ] Criterion 2

## Blocked by

- A reference to each blocking ticket, or "None (can start immediately)". Omit this section when blockers were set as native edges.

</issue-template>

In either form, avoid specific file paths or code snippets: they go stale fast. Exception: if a prototype produced a snippet that encodes a decision more precisely than prose can (state machine, reducer, schema, type shape), inline it and note briefly that it came from a prototype. Trim to the decision-rich parts, not a working demo, just the important bits.
