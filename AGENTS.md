# Bristle Paint

For a new painting, [choose the canvas and kit](README.md#start-with-the-oil-flat) before creating the journal. For a saved painting, reopen its journal with `python3 paint.py serve JOURNAL --context`. Send the opening reply’s `discover` request for tools and examples on that canvas.

For an original brief, use [Paint from imagination](Agent-guide.md#paint-from-imagination) to choose the first arrangement, judge the block-in and decide when to replenish a charge.

The simulator lives in `engine/`. The [evaluation runner](evaluation/README.md) compares changes with saved cases. Keep scratch journals and renders in `work/`. Some tracked files under `outputs/` are regression inputs.

For an oil replay, use the fresh-oil Studio movie from `paint.py relief-replay render`. [Capture and export](integrations/fframes/README.md)

For repository changes, follow the [issue, validation and review route](CONTRIBUTING.md).

When changing painting terminology or architecture, start with the [domain guide](docs/agents/domain.md).
