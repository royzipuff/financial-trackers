# Maintaining the financial-trackers plugin

This repository is a Claude Code plugin marketplace with one plugin,
`plugins/financial-trackers/`. Users install it (README.md); this file is for working
on the code.

| Path | What |
|---|---|
| `.claude-plugin/marketplace.json` | The marketplace: lists the plugin |
| `plugins/financial-trackers/.claude-plugin/plugin.json` | The plugin. **Bump `version` (here and in marketplace.json) on every change users should get** |
| `plugins/financial-trackers/skills/*/SKILL.md` | The four commands. They refer to the plugin's files as `${CLAUDE_PLUGIN_ROOT}/…` and run from the user's data folder |
| `plugins/financial-trackers/reference/rules.md` | Login and safety rules every skill reads first |
| `plugins/financial-trackers/tools/` | The code: one folder per tool (`extraction/extract.js` runs in the logged-in page; a Python package builds the snapshot), plus `fx.py` (data folder, USD/NIS rate) and `scraper_fetch.py` |

## Rules

- **No real data in this repository, ever.** Test fixtures are made up. Never copy a
  real snapshot, statement, account or card number, merchant list or amount in here,
  including into comments, SELECTORS.md or examples. A site change is documented in
  generic words.
- **The user's data lives in their data folder** (`fx.project_root()`: `$TRACKERS_HOME`
  or the current folder), never in the plugin's folder, which an update replaces.
- **Read-only.** Nothing may pay, transfer, trade or change a setting.
- The login rule in `reference/rules.md` is not negotiable: no tool reads a login page.

## Tests

Offline, on made-up data: `cd plugins/financial-trackers/tools/<tool> && python3 -m pytest tests/ -q`.
Validate the manifests: `claude plugin validate .` and `claude plugin validate plugins/financial-trackers`.
