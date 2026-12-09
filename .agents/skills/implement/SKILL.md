---
name: implement
description: "Implement one ticket on its own branch: build a working prototype, run a quick verify check, and open a pull request."
disable-model-invocation: true
---

<!-- Adapted from Matt Pocock's skills 1.3.2 (MIT, see LICENSE-mattpocock-skills) for prototype-first hackathon speed: one ticket per branch, direct prototyping with a quick smoke/outcome verify pass before opening a PR. -->

# Implement

Implement the ticket the user names, and only that ticket. Call the Skill tool with `principles` first.

The issue tracker should have been provided to you in `docs/agents/issue-tracker.md`. If not, tell the user to run `/setup-agent-harness`.

1. **Read the ticket** as `docs/agents/issue-tracker.md` describes, and state its title and acceptance criteria before starting. If the reference is ambiguous, ask. If a blocker is still open, stop and tell the user.
2. **Branch.** Pull `main`, then work on the ticket's own branch, named after the ticket. Start the ticket as the tracker file describes.
3. **Build the prototype.** State the quick smoke or outcome check for each acceptance criterion inline, then build the working prototype directly—prioritise a demoable end-to-end result over abstractions or edge-case hardening.
4. **Verify.** Call the `verify` skill once the prototype produces output; fix breakage and re-run until the acceptance criteria pass and a short **Verify** entry is on the ticket.
5. **Commit and push** to the ticket's branch with commit messages naming the ticket, and open a pull request that names it. Put generated caches/build output outside `verify/` into `.gitignore`.

Work outside the ticket's scope stays off this branch: note it for the user.

Done when the **Verify** entry on the ticket says ready to merge and the pull request is open.
