---
name: verify
description: "Check a prototype against its ticket's acceptance criteria and report whether it is ready to merge. Use before calling work done and on a pull request before merging."
---

<!-- Prototype-first verify: checks that the demo/outcome works against the ticket's acceptance criteria and skims the diff for breakage or secrets. -->

# Verify

Verify checks a prototype against its ticket, once during implementation and on a pull request before merging. Merging belongs to `close`.

The input is the ticket: inside `implement`, the ticket being worked on; on a pull request, the ticket it names. If none is named, ask. Read it as `docs/agents/issue-tracker.md` describes. Everything you generate to look at goes to `verify/<ticket>/` (gitignored), named by the ticket's ID exactly as the tracker writes it, for example `verify/GRO-12/moment.png`.

1. **Criteria.** For each acceptance criterion, run a quick smoke test or outcome check (command output, metric, file, or visual saved to `verify/<ticket>/`). For criteria judged by a person, save and describe the visual in one sentence; the person decides.
2. **Inspect output.** Run the checks, open any generated visuals in `verify/<ticket>/`, and read error logs in full.
3. **Sanity-check the diff.** Skim the diff against `main` for actual breakage, leaked secrets, or stray generated files that belong in `.gitignore`. Note out-of-scope changes for the user.
4. **Fix and repeat** while working until the acceptance criteria pass; on a pull request, list what fails instead.
5. **Report.** Post a brief **Verify** log entry on the ticket (2–4 lines): the commit checked, pass/fail per criterion, anything not checked, and the verdict (**ready to merge** or **changes needed**).

Done when every acceptance criterion has been checked and passed (or its visual is saved and described for a person), the diff is free of obvious breakage or secrets, and the **Verify** entry is on the ticket.
