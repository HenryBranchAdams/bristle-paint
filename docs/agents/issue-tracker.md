# Issue tracker

Issues and specs live in [GitHub Issues](https://github.com/HenryBranchAdams/bristle-paint/issues) for `HenryBranchAdams/bristle-paint`. Use the `gh` CLI and the [contributor workflow](../../CONTRIBUTING.md).

- Read a ticket with `gh issue view <number> --repo HenryBranchAdams/bristle-paint --json number,title,body,labels,comments`.
- Find related tickets with `gh issue list --repo HenryBranchAdams/bristle-paint --state open` and the relevant search or label filters.
- When asked to publish a spec or ticket, create a GitHub issue in this repository. Use `gh issue create --repo HenryBranchAdams/bristle-paint --title "..." --body-file <file>` for a multiline body.
- Use GitHub's native sub-issues and dependencies for parent-child and blocking relationships when available. Otherwise, record the parent or blocker in the issue body.
- Use the [triage label mapping](triage-labels.md) when applying a triage role.

**PRs as a request surface: no.**
