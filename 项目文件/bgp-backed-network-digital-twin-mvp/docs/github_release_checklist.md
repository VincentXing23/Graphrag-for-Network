# GitHub Release Checklist

Use this checklist before publishing the repository or making it broadly visible.

## Required

- Add a `LICENSE` file with the chosen open-source or private-use license.
- Confirm `.env` and any real credentials are not committed.
- Confirm `data/indexed/` contains no runtime registry, vector cache, or private document chunks.
- Confirm `docs_kb/` contains only public-safe seed material.
- Confirm sample/live/scale data contains no customer identifiers, private IP plans, or proprietary configs.
- Run `python -m pytest`.
- Run the Markdown link and encoding checks described in the current maintenance notes or CI.

## Recommended

- Add a CI workflow for tests and basic docs checks.
- Add screenshots or a short GIF of the workbench.
- Add issue templates for bug reports and feature requests.
- Add a security contact or private disclosure process if the repo becomes public.
- Tag the first public release after the README, docs, and built-in snapshots are aligned.

## Boundaries to Keep Visible

- This MVP explains and analyzes network state; it does not configure or control devices.
- GraphRAG output is explanatory evidence, not a source of truth.
- The scale scenario is deterministic graph reasoning, not a real BGP simulator.
