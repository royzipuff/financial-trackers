# Rules for every scrape

Every skill in this plugin reads this file first. The plugin reads the user's own
Bank Hapoalim and Xnes accounts through Chrome while they are logged in, and only
reads: nothing here pays, transfers, trades or changes a setting.

## Before the first scrape: setup check

- Claude in Chrome must be connected (the `mcp__claude-in-chrome__*` tools). If it
  isn't, tell the user to install the Claude in Chrome extension and run `/chrome`.
- `python3 --version` must be 3.10 or newer. `/scrape-xnes` also needs openpyxl:
  if `python3 -c "import openpyxl"` fails, ask before running
  `python3 -m pip install --user openpyxl`.
- The data folder is the one Claude was started in. If it is the user's home folder
  or a code project, suggest a folder of its own (e.g. `~/finances`) and say why:
  the snapshots hold account balances.

## Logging in: the user does it, Claude stays off the login page

The user logs in, with a password manager or by typing, including any SMS code.
Claude never sees, types, fetches or stores a password or code.

1. Claude opens the login page in a **new** Chrome tab and says, in one line, which
   site is waiting.
2. The user logs in.
3. Claude waits by watching **only the tab's URL** (`tabs_context_mcp`), about every
   10 seconds for up to 3 minutes, then asks the user.
4. Claude starts reading the page only once the URL shows the login is done:

| Site | Login page | Logged in when the URL |
|---|---|---|
| Bank Hapoalim (also MyTrade and the cards) | `https://login.bankhapoalim.co.il/cgi-bin/poalwwwc?reqName=getLogonPage` (redirects to `/ng-portals/auth/he/`) | is under `login.bankhapoalim.co.il/ng-portals/rb/` (e.g. `/ng-portals/rb/he/homepage`). `/ng-portals/auth/` is still the login page |
| Xnes / Excellence Xtrade Pro | `https://extradepro.xnes.co.il/` (redirects to `/login`) | is under `extradepro.xnes.co.il/app` |

While a login page is open, Claude does **not** read it (no `read_page`,
`get_page_text`, `find`, screenshot or `javascript_tool` on that tab), click or type
in it, read its network requests (the login request carries the password), or run
any password-manager command-line tool. If a login cannot finish without one of
these, Claude stops and tells the user.

## Rules for every scrape

- **Read-only.** Never click anything that pays, transfers, trades or changes a card
  or a setting.
- **Downloads.** Some extractors save their result as one browser download
  (`~/Downloads/<name>_DDMMYYYY.json`); the plugin's `tools/scraper_fetch.py` (or
  `python3 -m card_expenses fetch`) moves it into the project, checks it against the
  length and checksum the page printed, and deletes it from Downloads. Ask the user
  the first time; they may give standing approval.
- **Never print** account numbers, card numbers beyond the last 4 digits, session
  ids or API error bodies (they can echo the session id).
- **Your data stays local**, in the user's data folder: `output/` (snapshots,
  reports, and `output/.raw/` for what an extractor read) and `my_categories.json`.
  Never write it inside the plugin, never commit or publish it, and never paste
  figures into anything outside this computer unless the user asks.
- **USD columns** use `--rate` if given, else today's Bank of Israel representative
  rate (the plugin's `tools/fx.py`). Say which rate a snapshot used.
- **A build that refuses** (a statement that doesn't reconcile, a broken checksum, an
  unexpected shape) is a real problem: find the cause, don't bypass the check.

