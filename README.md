# Financial Trackers

A Claude Code plugin that takes snapshots of your own Bank Hapoalim and Xnes
(Excellence Xtrade Pro) accounts, through Chrome, while you are logged in.
Everything it reads stays on your computer.

| Type in Claude Code | You get |
|---|---|
| `/scrape-hapoalim` | Bank balances (₪ and foreign currency), your cards' next charge, the mortgage balance |
| `/scrape-xnes` | Your Xnes holdings as an `.xlsx` (same layout as the platform's own export), with cash |
| `/scrape-mytrade` | Every security in your Poalim MyTrade account, with totals in ₪ and $ |
| `/hapoalim-cc-analysis` | Your Hapoalim credit-card spending: per month, per business, categories, recurring charges, flags |

It only reads. It never pays, transfers, trades or changes anything.

## Install (once)

You need:
1. **Claude Code**: https://claude.com/claude-code
2. **Google Chrome** with the **Claude in Chrome** extension, connected to Claude Code
   (in Claude Code, `/chrome`).
3. **Python 3.10+**, and for `/scrape-xnes`: `python3 -m pip install --user openpyxl`.
4. Access to this private repository (accept the GitHub invitation), with git able to
   reach GitHub on your computer (`gh auth login` is the easiest way).

Then, in Claude Code:

```
/plugin marketplace add royzipuff/financial-trackers
/plugin install financial-trackers@financial-trackers
```

The install only prints "Successfully installed"; it does not list the commands.
They are the four in the table above. To see them in Claude Code, type
`/financial-trackers` and pick from the menu (each also appears under its full
name, e.g. `/financial-trackers:scrape-hapoalim`; the short `/scrape-hapoalim`
works too). If they don't show up, restart Claude Code.

## Use

Make a folder for your data and start Claude Code there:

```
mkdir -p ~/finances && cd ~/finances && claude
```

Then type, for example, `/scrape-hapoalim`:

1. Claude opens the bank's login page in a new Chrome tab and tells you it's waiting.
2. **You log in**: a password manager or typing, and the SMS code if one comes.
   Claude does not look at the login page and never handles your password; it only
   watches the tab's address to know when you're in.
3. Claude reads your accounts from the site's own data and writes the snapshot to
   `output/` in that folder, and shows you a short summary.

Some scrapes save one file to `~/Downloads` on the way; Claude asks the first time,
moves it into your folder and deletes it from Downloads.

**Your data folder** (`~/finances` above) holds `output/bank/`, `output/xnes/`,
`output/mytrade/`, `output/cards/` and, once you've answered Claude's questions about
businesses it couldn't place, `my_categories.json`. The plugin never writes into its
own folder, so updates never touch your data.

## Updates

Banks change their sites. When a scraper is fixed here, update with
`/plugin marketplace update financial-trackers` (or turn on auto-update in
`/plugin`). If a scrape breaks before that, ask Claude to look: each tool's
`extraction/SELECTORS.md` explains how the site's data was mapped.
