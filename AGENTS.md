# Bristle Paint

Start or resume a painting with `python3 paint.py serve work/painting.sqlite`. The opening reply's `discover` field contains `{"op":"capabilities"}`. Send that JSON object to see the painting's tools and ask for examples in its own coordinates.

The simulator lives in `engine/`. The [evaluation runner](evaluation/README.md) compares changes with saved cases. Keep scratch journals and renders in `work/`. Some tracked files under `outputs/` are regression inputs.

For an oil replay, use the fresh-oil Studio movie from `paint.py relief-replay render`. [Capture and export](integrations/fframes/README.md)

For repository changes, follow the [issue, validation and review route](CONTRIBUTING.md).

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues. See [Issue tracker](docs/agents/issue-tracker.md).

### Triage labels

Use the repository's [triage label mapping](docs/agents/triage-labels.md).

### Domain docs

When reviewing architecture or changing painting terminology, start with the [domain guide](docs/agents/domain.md) for the journal vocabulary and relevant decisions.
