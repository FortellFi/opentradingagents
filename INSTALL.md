# Installing opentradingagents

opentradingagents is a library of trading indicators and techniques, a CLI, and a live
dashboard. It runs in two ways:

- **As a Claude Code plugin** — Claude Code downloads the marketplace and loads the skills
  automatically. This is the richest path and the one the README points at.
- **As a repository any coding agent reads** — the repo ships an [`AGENTS.md`](AGENTS.md)
  that tells Codex, Cursor, Gemini CLI, GitHub Copilot, Windsurf and others what the project
  is and which skills to read. You clone the repo, point the agent at it, and run the CLI
  with `python3 bin/opentradingagents …` (no install step).

Everything here writes only inside your own home directory or the cloned folder. **No admin
rights are needed, on any platform.**

The two names this document uses everywhere come straight from the manifests and must match
exactly:

- marketplace name: **`opentradingagents`** (`.claude-plugin/marketplace.json`)
- plugin id: **`opentradingagents@opentradingagents`** (plugin `opentradingagents` from the
  `opentradingagents` marketplace)

---

## Pick your agent and operating system

| Agent | macOS | Windows | Linux |
|-------|-------|---------|-------|
| **Claude Code** (terminal, desktop app, VS Code / JetBrains) | [Claude Code](#claude-code) | [Claude Code](#claude-code) | [Claude Code](#claude-code) |
| **OpenAI Codex** (CLI + IDE extension) | [OpenAI Codex](#openai-codex) | [OpenAI Codex](#openai-codex) | [OpenAI Codex](#openai-codex) |
| **Cursor** | [Cursor](#cursor) | [Cursor](#cursor) | [Cursor](#cursor) |
| **Gemini CLI** | [Gemini CLI](#gemini-cli) | [Gemini CLI](#gemini-cli) | [Gemini CLI](#gemini-cli) |
| **GitHub Copilot** (VS Code) | [GitHub Copilot](#github-copilot-vs-code) | [GitHub Copilot](#github-copilot-vs-code) | [GitHub Copilot](#github-copilot-vs-code) |
| **Windsurf** | [Windsurf](#windsurf) | [Windsurf](#windsurf) | [Windsurf](#windsurf) |
| **GrokBot** (Linux, its own cloud computer) | [GrokBot](#grokbot) | [GrokBot](#grokbot) | [GrokBot](#grokbot) |
| **Any other agent or LLM** | [Any other agent](#any-other-agent-or-llm) | [Any other agent](#any-other-agent-or-llm) | [Any other agent](#any-other-agent-or-llm) |

Claude Code is the only agent whose steps change a lot between operating systems (settings
file and cache paths). For every other agent the project file is the same on all three; the
only per-OS difference is how you run Python and clone the repo — see
[Requirements](#requirements).

---

## Requirements

- **Python 3.9 or newer** for the CLI and dashboard. The Claude Code plugin loads its skills
  without Python, but running a backtest or the dashboard needs it.
- **Git** to clone the repo for the non-plugin paths.

### Check your Python

- **macOS / Linux** — in a terminal:
  ```bash
  python3 --version
  ```
- **Windows** — in PowerShell or Command Prompt, `python3` is usually installed as `py`:
  ```powershell
  py --version
  ```
  If `py` is missing, try `python --version`. Install Python from
  <https://www.python.org/downloads/> (tick "Add python.exe to PATH"); no admin rights
  required if you choose "Install for me only".

Throughout this document, where macOS/Linux use `python3`, **Windows users substitute `py`**
(or `python`). Nothing here needs `sudo` or an administrator account.

---

## Claude Code

Claude Code can install opentradingagents as a plugin. The slash commands and the
`claude plugin …` CLI do the same thing; use whichever your surface offers. If your machine
has no `claude` binary and no in-app plugins UI (for example the desktop app on some
setups), use the [hand-edited settings](#claude-code-by-hand-editing-settingsjson) route.

> **An install is not "done" when the command returns.** Plugins load only when a
> conversation **starts**, so the plugin's files and skills appear in the *next* conversation,
> not the one you ran the command in. See [Is it installed?](#claude-code-is-it-installed)
> before you believe it worked.

### Claude Code in a terminal

**Slash commands (inside a Claude Code session):**

```
/plugin marketplace add FortellFi/opentradingagents
/plugin install opentradingagents@opentradingagents
```

Then either run `/reload-plugins` or start a new conversation, and run the
[check](#claude-code-is-it-installed).

**`claude` CLI (from your shell, for scripts or `claude -p` where `/plugin` is unavailable):**

```bash
claude plugin marketplace add FortellFi/opentradingagents
claude plugin install opentradingagents@opentradingagents
```

`claude plugin install` defaults to **user scope**. Add `--scope project` to enable it only
for the current project instead.

### Claude Code in the desktop app

The desktop app has no `claude` binary. Use the in-app plugins UI, or the
[hand-edited settings](#claude-code-by-hand-editing-settingsjson) route below.

1. In a Code session, click the **`+`** button next to the prompt box, then **Add plugins**
   (also reachable as **Plugins → Browse plugins** / **Manage plugins**).
2. Add the marketplace `FortellFi/opentradingagents`, then install the
   `opentradingagents` plugin and choose a scope.
3. Start a new conversation and run the [check](#claude-code-is-it-installed).

### Claude Code in an IDE extension

- **VS Code** — type `/plugins` (plural) in the prompt box to open **Manage plugins**, then
  use the **Marketplaces** and **Plugins** tabs to add `FortellFi/opentradingagents` and
  install `opentradingagents`.
- **JetBrains** — the extension runs Claude Code in the IDE's integrated terminal, so use the
  [terminal slash commands](#claude-code-in-a-terminal) there.

The terminal, the desktop app's local sessions, and the VS Code extension share the same
settings files and plugin cache, so a user-scope install in one is available in the others.
(Cloud sessions on claude.ai/code do **not** load plugins installed on your computer.)

### Claude Code by hand-editing settings.json

Use this when there is no `claude` binary and no plugins UI. You edit two keys in your user
`settings.json`.

**The file to edit, per OS:**

| OS | User settings.json |
|----|--------------------|
| macOS | `~/.claude/settings.json` |
| Linux | `~/.claude/settings.json` |
| Windows | `%USERPROFILE%\.claude\settings.json` |

**Back up the file first.** If it does not exist yet, create it with the content below.

- macOS / Linux: `cp ~/.claude/settings.json ~/.claude/settings.json.bak`
- Windows (PowerShell): `Copy-Item $env:USERPROFILE\.claude\settings.json $env:USERPROFILE\.claude\settings.json.bak`

Add these two keys. The `extraKnownMarketplaces` shape below is the documented **git source**
form, with this repository's URL filled in:

```json
{
  "extraKnownMarketplaces": {
    "opentradingagents": {
      "source": {
        "source": "git",
        "url": "https://github.com/FortellFi/opentradingagents.git",
        "ref": "main"
      }
    }
  },
  "enabledPlugins": {
    "opentradingagents@opentradingagents": true
  }
}
```

**If `settings.json` already has other settings**, do not replace the file. Merge: add the
`opentradingagents` entry inside any existing `extraKnownMarketplaces` object, and add the
`"opentradingagents@opentradingagents": true` line inside any existing `enabledPlugins`
object, leaving every other marketplace and plugin untouched. Keep the JSON valid (commas
between entries, no trailing comma). Start a new conversation and run the
[check](#claude-code-is-it-installed).

### Claude Code: already installed, or updating

An install is keyed by the plugin's version in its manifest, so bumping your copy to the
latest `main` is an **update**, not a reinstall.

- **Slash commands:** `/plugin marketplace update opentradingagents` (refreshes the
  marketplace and the plugin), then `/reload-plugins` or a new conversation. You can also use
  the **Installed** tab's **Update now** in the `/plugin` panel.
- **CLI:** `claude plugin update opentradingagents@opentradingagents`

The current version number is shown from **0.2.0** onward by `opentradingagents --version`
(run it with `python3 bin/opentradingagents --version` from a clone, or `opentradingagents
--version` after `pip install -e .`). The plugin cache folder is named by version
(see below), so you can read the installed version from its path too.

### Claude Code: uninstall (clean undo)

Two things to remove: the **settings entries** and the **cached files**.

1. **Settings entries.**
   - Slash command: `/plugin uninstall` (opens the panel; disable/remove the plugin there),
     and `/plugin marketplace remove opentradingagents` to drop the marketplace.
   - CLI: `claude plugin uninstall opentradingagents@opentradingagents` then
     `claude plugin marketplace remove opentradingagents`.
   - By hand: delete the `"opentradingagents@opentradingagents"` line from `enabledPlugins`
     and the `"opentradingagents"` entry from `extraKnownMarketplaces` in your
     `settings.json` (restore your `.bak` if you prefer). Removing a marketplace can also
     uninstall the plugins you installed from it.
2. **Cache.** Delete the plugin's cache folder:
   - macOS / Linux: `rm -rf ~/.claude/plugins/cache/opentradingagents`
   - Windows (PowerShell): `Remove-Item -Recurse -Force $env:USERPROFILE\.claude\plugins\cache\opentradingagents`

The plugin cache root is `~/.claude/plugins` (installed versions live under
`cache/<marketplace>/<plugin>/<version>/`, i.e.
`~/.claude/plugins/cache/opentradingagents/opentradingagents/<version>/`). The
`%USERPROFILE%\.claude\plugins` path on Windows follows the documented rule that `~/.claude`
means `%USERPROFILE%\.claude` on Windows; an explicit Windows cache path is not spelled out
in the docs.

### Claude Code: Is it installed?

Plugins load **only when a conversation starts**, so a freshly installed plugin shows up in
the **next** conversation, not the one you ran the command in. A missing plugin folder right
after install is expected, not a failure.

1. **Start a brand-new conversation.**
2. Ask: **"what can opentradingagents do?"**
3. You should see it describe its skills — watching and backtesting strategies, the
   dashboard, writing and porting strategies, and trading on an exchange. If it does, the
   install is done.
4. From **0.2.0** onward you can also confirm the version: ask it to run
   `opentradingagents --version` (or run `python3 bin/opentradingagents --version` yourself
   from a clone).

**If the skills do not appear**, check, in order:
- `settings.json` has **both** entries — `opentradingagents` under `extraKnownMarketplaces`
  **and** `"opentradingagents@opentradingagents": true` under `enabledPlugins`;
- the cache folder exists:
  `~/.claude/plugins/cache/opentradingagents/opentradingagents/`
  (`%USERPROFILE%\.claude\plugins\cache\...` on Windows).

### Claude Code: troubleshooting

- **The plugin folder is missing right after install.** Expected. The files arrive when a
  new conversation starts. Start one, then check the cache folder.
- **The skills still don't appear in a new conversation.** Confirm both settings entries
  exist (above), run `/reload-plugins`, and start another new conversation. Check the cache
  folder is present and non-empty.
- **An old version seems cached.** Update (above), then delete any stale version folder under
  `~/.claude/plugins/cache/opentradingagents/opentradingagents/` and start a new conversation
  so the current version is fetched. Confirm with `opentradingagents --version` (0.2.0+).

---

## OpenAI Codex

Codex reads [`AGENTS.md`](AGENTS.md) from the repository automatically, so **no extra file is
needed** — this repo already ships one at its root. There is no plugin to install.

1. **Clone and open the repo:**
   ```bash
   git clone https://github.com/FortellFi/opentradingagents.git
   cd opentradingagents
   codex
   ```
   (Install Codex with `npm install -g @openai/codex` or `brew install --cask codex`; Windows
   has its own installer. In the VS Code / Cursor / Windsurf Codex extension, open the Codex
   sidebar in the cloned folder instead of running `codex`.)
2. **Run the CLI** when Codex needs it: `python3 bin/opentradingagents list` (Windows:
   `py bin\opentradingagents list`). No install required.
3. **Is it working?** Ask Codex **"read AGENTS.md and tell me what opentradingagents can
   do"**. Codex reads `AGENTS.md` files before doing any work; a correct answer naming the
   skills and the CLI means it picked the file up. Codex has no dedicated "show my
   instructions" command as of 2026-12-16, so confirm by its answer.
4. **Remove it:** delete the cloned folder. (Codex has no global entry to clean up unless you
   created `~/.codex/AGENTS.md` yourself.)

**Name it once** so the desk credits its actions to this agent, not to no one:
`python3 bin/opentradingagents agent --set codex`. One name is saved per computer; to run two
agents on one computer, set `OPENTRADINGAGENTS_AGENT` for each instead (it wins over the saved
name).

Codex discovers `AGENTS.md` at the project root and in directories on the path to the file it
is working on, and also reads a global `~/.codex/AGENTS.md` if you have one. Per-OS, only the
Python command differs (`python3` vs `py`).

---

## Cursor

Cursor reads an `AGENTS.md` at the project root automatically ("Create an AGENTS.md file in
your project root. … Cursor picks it up automatically"), and it reads `CLAUDE.md` the same
way. This repo ships both, so **no extra file is needed**.

1. **Clone and open the folder in Cursor:**
   ```bash
   git clone https://github.com/FortellFi/opentradingagents.git
   ```
   Then **File → Open Folder** on the cloned `opentradingagents` directory.
2. **Run the CLI** from Cursor's integrated terminal: `python3 bin/opentradingagents list`
   (Windows: `py bin\opentradingagents list`).
3. **Is it working?** In Agent/Chat, ask **"what can opentradingagents do?"**. Rules and
   `AGENTS.md` apply to Agent (Chat) only — not Tab completion or Inline Edit — so check
   there. A reply that names the skills and CLI means it was read.
4. **Remove it:** delete the cloned folder. If you later add project rules under
   `.cursor/rules/*.mdc`, remove those too.

**Name it once** so the desk credits its actions to this agent, not to no one:
`python3 bin/opentradingagents agent --set cursor`. One name is saved per computer; to run two
agents on one computer, set `OPENTRADINGAGENTS_AGENT` for each instead (it wins over the saved
name).

Per-OS, only the Python command differs. (Cursor's docs at `cursor.com/docs/context/rules`
currently redirect to a Grok-branded docs mirror; the AGENTS.md wording above is quoted from
the official Cursor docs as surfaced on 2026-12-16.)

---

## Gemini CLI

Gemini CLI loads a **`GEMINI.md`** context file by default; it does **not** read `AGENTS.md`
unless you configure it to. This repo ships a short `GEMINI.md` at the root that points the
CLI to [`AGENTS.md`](AGENTS.md), so it works out of the box.

1. **Clone and start:**
   ```bash
   git clone https://github.com/FortellFi/opentradingagents.git
   cd opentradingagents
   gemini
   ```
   (Install with `npm install -g @google/gemini-cli`, `npx @google/gemini-cli`, or
   `brew install gemini-cli`.)
2. **Run the CLI:** `python3 bin/opentradingagents list` (Windows: `py bin\opentradingagents
   list`).
3. **Is it working?** Run **`/memory show`** inside Gemini CLI to see the concatenated context
   it loaded (and `/memory list` for the file paths); the CLI footer also shows the number of
   loaded context files. The `GEMINI.md` content, which points at `AGENTS.md`, should be
   there.
4. **Remove it:** delete the cloned folder, or delete `GEMINI.md` and run `/memory refresh`
   (some builds name it `/memory reload`).

**Name it once** so the desk credits its actions to this agent, not to no one:
`python3 bin/opentradingagents agent --set gemini-cli`. One name is saved per computer; to run
two agents on one computer, set `OPENTRADINGAGENTS_AGENT` for each instead (it wins over the
saved name).

Instead of the `GEMINI.md` pointer you can set `context.fileName` in your Gemini settings to
include `AGENTS.md` (e.g. `{ "context": { "fileName": ["AGENTS.md", "GEMINI.md"] } }`).

> **Note (checked 2026-12-16):** Gemini CLI's own README states it moved to "Enterprise Code
> Assist only", and that free and Google AI Pro/Ultra access moved to **Antigravity CLI**
> (`agy`) on 2026-06-18. If you are on a free or Pro account, use Antigravity CLI; it reads
> the same repository the same way.

---

## GitHub Copilot (VS Code)

GitHub Copilot's documented repository-instructions file is
**`.github/copilot-instructions.md`**. This repo ships a short one that points Copilot to
[`AGENTS.md`](AGENTS.md), so Copilot Chat picks the project up with no setup. (Copilot can
also read an `AGENTS.md` at the workspace root directly; the pointer avoids depending on that
newer, setting-gated behaviour.)

1. **Clone and open the folder in VS Code:**
   ```bash
   git clone https://github.com/FortellFi/opentradingagents.git
   ```
   **File → Open Folder** on the cloned directory.
2. **Run the CLI** from the VS Code terminal: `python3 bin/opentradingagents list` (Windows:
   `py bin\opentradingagents list`).
3. **Is it working?** Ask a question in Copilot Chat, then open the response's **References**
   list — the `.github/copilot-instructions.md` file is listed there when it was used.
   (Custom instructions are not shown in the chat body; the References list is the check.)
4. **Remove it:** delete the cloned folder, or turn custom instructions off in VS Code
   **Settings** (search "instruction file", clear **Code Generation: Use Instruction Files**).
   A per-user file at `~/.copilot/copilot-instructions.md` applies across projects if you ever
   add one.

**Name it once** so the desk credits its actions to this agent, not to no one:
`python3 bin/opentradingagents agent --set copilot`. One name is saved per computer; to run two
agents on one computer, set `OPENTRADINGAGENTS_AGENT` for each instead (it wins over the saved
name).

Per-OS, only the Python command differs; the instruction file path is the same on all three.

---

## Windsurf

Windsurf reads an `AGENTS.md` at the project root as an always-on rule, and still imports the
legacy `.windsurf/rules/*.md` files. This repo ships `AGENTS.md`, so **no extra file is
needed**.

1. **Clone and open the folder in Windsurf** (File → Open Folder):
   ```bash
   git clone https://github.com/FortellFi/opentradingagents.git
   ```
2. **Run the CLI** from Windsurf's terminal: `python3 bin/opentradingagents list` (Windows:
   `py bin\opentradingagents list`).
3. **Is it working?** Ask Cascade **"what can opentradingagents do?"**. Open the agent's
   **Customize → Rules** tab, which lists what the agent has loaded; `AGENTS.md` should be
   there. A reply naming the skills and CLI confirms it.
4. **Remove it:** delete the cloned folder.

**Name it once** so the desk credits its actions to this agent, not to no one:
`python3 bin/opentradingagents agent --set windsurf`. One name is saved per computer; to run two
agents on one computer, set `OPENTRADINGAGENTS_AGENT` for each instead (it wins over the saved
name).

> **Note (checked 2026-12-16):** `docs.windsurf.com` currently redirects to `docs.devin.ai`
> (the successor Devin Desktop docs), where the project-rules directory is named
> `.devin/rules/*.md`; the legacy `.windsurf/rules/*.md`, `.windsurf/global_rules.md`,
> `.windsurfrules` and `AGENTS.md` files are stated to still load. A dedicated
> disable/remove toggle for rules is not documented on that page.

---

## GrokBot

GrokBot has its own computer in the cloud, can use skills, and can save a workflow as a
routine that runs again on its own ([introducing GrokBot](https://grok.com/news/introducing-grok-bot),
[best practices for team bots](https://grok.com/guides/bot/best-practices-for-building-team-bots)).
So opentradingagents runs on GrokBot's computer, not on yours, and you open the dashboard
through a private link. Your own operating system does not matter.

1. **Paste this one sentence to GrokBot:**

   > Install opentradingagents from https://github.com/FortellFi/opentradingagents on your
   > computer, read its AGENTS.md and skills/opentradingagents-remote/SKILL.md, then follow
   > that skill step by step to give me a private link to the dashboard.

   GrokBot clones the repo, checks Python, asks what the link should be able to do (read only,
   view and stop, or full control; view lets anyone with the link and a code press Stop all
   trading, which closes every open position at once), and sends the link and the access code in
   two separate messages. The link starts read only. You raise it yourself, with a passphrase
   only you know (point 3); no command lets GrokBot raise it, and it never asks for the passphrase.
2. **Who is acting:** so the dashboard credits GrokBot for what it does, it runs
   `opentradingagents agent --set grokbot` once (or puts `export OPENTRADINGAGENTS_AGENT=grokbot`
   in front of each command).
3. **A new code** whenever you need one: ask GrokBot "give me a new dashboard code".
   **More control:** the first passphrase is set only on the page of the computer that runs the
   dashboard, so you need a way to GrokBot's computer itself: its own browser, or an SSH tunnel
   (see [what the link may do](#what-the-link-may-do)). Without one, the link stays read only.
4. **Between chats:** whether GrokBot's files and running programs are still there in a later
   chat is not documented. To check, ask GrokBot to run `opentradingagents remote` (it says
   whether remote access is running, and its link). To start it again, ask "start the
   opentradingagents dashboard with remote access again and send me the new link". A routine
   that runs that check and starts it again when it is not running is one way to keep it up.
5. **Keys:** see [exchange keys on a cloud computer](#exchange-keys-on-a-cloud-computer) before
   you connect any exchange there.
6. **Remove it:** ask GrokBot to stop the dashboard it started and delete the cloned folder
   and `~/.opentradingagents`.

---

## Any other agent or LLM

Anything that can read files in a repo and run a shell command can use opentradingagents.

1. **Clone the repo:**
   ```bash
   git clone https://github.com/FortellFi/opentradingagents.git
   cd opentradingagents
   ```
2. **Point the agent at the guide:** tell it to read [`AGENTS.md`](AGENTS.md) (it names the
   skills in `skills/` to read before acting) and the matching `skills/*/SKILL.md`.
3. **Run the CLI with no install:**
   ```bash
   python3 bin/opentradingagents list      # macOS / Linux
   py bin\opentradingagents list           # Windows
   ```
   The dashboard runs with `python3 bin/opentradingagents dashboard`. No `pip install` is
   required; Python 3.9+ and the standard library (plus PyYAML in the core) are enough.
4. **Is it working?** The agent can answer "what can opentradingagents do?" from `AGENTS.md`,
   and `python3 bin/opentradingagents list` runs without error.
5. **Remove it:** delete the cloned folder.

**Name it once** so the desk credits its actions to this agent, not to no one:
`python3 bin/opentradingagents agent --set <name>` (fill in a short name). One name is saved per
computer; to run two agents on one computer, set `OPENTRADINGAGENTS_AGENT` for each instead (it
wins over the saved name).

---

## See the dashboard from another device

Off by default: the dashboard answers only on the computer that runs it
(`http://127.0.0.1:8765`). This is for when your agent runs on another computer, such as a
cloud computer, or you want the dashboard on your phone. It works the same with every agent,
and the [remote skill](skills/opentradingagents-remote/SKILL.md) walks your agent through it.

```bash
opentradingagents dashboard --remote            # local dashboard plus the remote listener
opentradingagents access-code                   # the current code, when it changes, until when it works
opentradingagents remote                        # what the link may do now, and who is signed in
opentradingagents remote --access read          # lower it (the command line can only lower)
```

- **A separate listener.** `--remote` adds a second listener on its own loopback port, 8766
  (`--remote-port`). The local one on 8765 does not change. A tunnel points at 8766, never at
  8765. Every request on 8766 needs a signed-in session, even one that looks local.
- **The code.** 10 digits, a new one every 10 minutes; the current and the previous code work.
  After 5 wrong codes, each wrong one makes the next try wait longer, up to a minute, so guessing
  stays hopeless. A browser that signed in before has its own count, so strangers never hold it
  up, and anyone already signed in keeps working. A browser stays signed in for 12 hours, until
  Sign out, or until `opentradingagents remote --end-sessions` signs everyone out.
- **The tunnel.** When `cloudflared` is installed, `--remote` starts a free Cloudflare quick
  tunnel itself and prints its link; it stops when the dashboard stops, in any way, also when the
  dashboard is killed. Its link changes each time it starts, the start line can take up to about
  a minute while it connects (the local page answers meanwhile), and a brand new link can take a
  few seconds before it opens. Nothing is downloaded for you. When `cloudflared` is somewhere
  unusual, name it with `--cloudflared <its full path>`. `opentradingagents remote` says whether
  the listener answers (`running`) and whether the tunnel is still up (`tunnel_running`).
- **Your own tunnel or a private network.** It must give an HTTPS address and forward it to
  `http://127.0.0.1:8766`; then start with `--public-host <its host name>` (`--no-tunnel`
  never starts cloudflared). Plain http or the computer's network IP will not work: the
  sign-in cookie is sent only over HTTPS, and the listener answers only on its own computer.
  With Tailscale, `tailscale serve --bg 8766` does this once HTTPS certificates are on for the
  tailnet (see [Tailscale Serve](https://tailscale.com/kb/1242/tailscale-serve) for the current
  syntax); `tailscale serve reset` turns it off.
- **Updates.** Remote pages check for news every few seconds, so they also work through
  tunnels that hold back a live stream.
- **The journal.** Sign-ins, sign-outs, wrong codes, slow-downs, unlocks, wrong passphrases, the
  passphrase set or changed, every raise and lower, and the link starting and stopping are
  journalled. So is every action taken over the link, marked `remote`, apart from your own clicks
  on this computer. Never the code, a cookie, the passphrase or the link.

### What the link may do

| Level | Anyone signed in with the code | A browser where your passphrase was entered |
|-------|-------------------------------|---------------------------------------------|
| read (the start) | sees everything, changes nothing | the same |
| view | also presses Stop all trading, which closes every open position at once, and Stop new trades, which opens nothing new | the same |
| full | view and stop only | everything the local page can do, except keys: also resume, allow new trades again and re-measure a loss floor |
| keys | view and stop only | also enters exchange keys, which pass through the tunnel company's servers |

- **The first passphrase** is set only on the page of the computer that runs the dashboard
  (`http://127.0.0.1:8765` there), never over the link and by no command, so nobody with the link
  and a code, and no agent by command, can set it before you. For a computer you reach only over
  SSH, run `ssh -L 8765:127.0.0.1:8765 <that computer>` on your own and open
  `http://127.0.0.1:8765`. With no way to that page, the link stays read only.
- **Raising** is done only on a dashboard page, with a passphrase only you know: the remote page
  once you are signed in, or this computer's own page. Both pages open a **Remote access** panel
  for this: on this computer from **Manage** on the calm "Remote access is on" banner at the top,
  and on the remote page from **Manage** in the top bar. The panel shows what the link may do now,
  lets you pick a level (with its risk note), carries the passphrase field when raising, and
  changes the passphrase. Set it once on this computer's page (12 to 200
  characters, typed twice); changing it needs the old one. It is stored only as a salted hash.
  Raising from a browser unlocks that browser; another browser enters the passphrase once to
  unlock. An unlock lasts as long as that browser's session. Wrong passphrases slow down, they
  never lock you out for good. No command sets, clears, shows or takes the passphrase, and your agent
  must never ask for it.
- **Lowering** is always allowed, from the page or the command line (`remote --access view`,
  `--access read`, `--keys off`). It applies at once, also to browsers already signed in, and
  ends every unlock: full control needs the passphrase again.
- **config.yaml** (`remote` in `~/.opentradingagents/config.yaml`) holds the most the link may
  do, but only what you approved on the page is in force. If the file says more, for example
  after a hand edit, the lower one wins and `opentradingagents remote` says so, naming both.
  An install that never approved anything starts at read.
- **A forgotten passphrase:** on the page of the computer that runs the dashboard, press
  **Manage**, then **Clear passphrase**. It removes it, makes the link read only with keys off,
  signs everyone out and writes it in the journal. No command does this. The code page and
  `opentradingagents remote` always show when a passphrase was set, so if one was set that you did
  not set, you can see it.

| Setting | Values | Default | Means |
|---------|--------|---------|-------|
| `remote.access` | `read`, `view`, `full` | `read` | the most the link may do; what is in force is also limited by what you approved on the page |
| `remote.allow_keys` | `true`, `false` | `false` | the most: keys over the link; only together with `full` |
| `remote.port` | a port | `8766` | the remote listener's loopback port |
| `remote.public_host` | a host name | none | the host name of your own tunnel or private network |

What this does not stop: a program running as the same user on the same computer, an agent with a
shell included, can read and edit the files in `~/.opentradingagents` and the code, and can call
this computer's own page the way a browser does. No setting here can lock it out. The aim is that
no command it is given raises its own access, and that you can see it in the journal and on the
page if that happens anyway.

### Exchange keys on a cloud computer

Never in the chat. Safest first:

1. **Keep live trading on your own computer.** Use the cloud computer for watching and paper.
2. **Type the key into the dashboard on the cloud computer itself**, in its own desktop or
   browser if it has one. The key then never crosses the tunnel or the chat.
3. **Through the remote link**, only if keys over the link are switched on. The tunnel
   company can technically see the key on the way.

In every case the key is **stored on the cloud computer**, in an owner-only file (there is no
Keychain there). Make a trade-only key: withdrawals off, an IP allow-list where the exchange
offers one, and revoke it when you are done.

---

## Documentation sources

Checked 2026-12-16.

**Claude Code (plugins, marketplaces, settings):**
- <https://code.claude.com/docs/en/plugins>
- <https://code.claude.com/docs/en/plugin-marketplaces>
- <https://code.claude.com/docs/en/plugins/install.md>
- <https://code.claude.com/docs/en/plugins/loading.md>
- <https://code.claude.com/docs/en/plugins/marketplace-reference.md>
- <https://code.claude.com/docs/en/settings>

**OpenAI Codex:**
- <https://learn.chatgpt.com/codex/agent-configuration/agents-md> (AGENTS.md discovery)
- <https://learn.chatgpt.com/docs/codex/cli> (running Codex, `/init`)
- <https://learn.chatgpt.com/docs/codex/ide> (IDE extension)
- <https://github.com/openai/codex> (install)

**Cursor:**
- <https://cursor.com/docs/context/rules> (AGENTS.md at project root; `.cursor/rules/*.mdc`)

**Gemini CLI:**
- <https://geminicli.com/docs/cli/gemini-md> (GEMINI.md, `context.fileName`)
- <https://geminicli.com/docs/reference/commands/> (`/memory` commands)
- <https://github.com/google-gemini/gemini-cli> (install; Antigravity CLI note)

**GitHub Copilot (VS Code):**
- <https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/customize-copilot/configure-custom-instructions/add-repository-instructions-in-your-ide> (`.github/copilot-instructions.md`, References check)
- <https://code.visualstudio.com/docs/agent-customization/custom-instructions> (AGENTS.md / instruction files)

**GrokBot** (checked 2026-12-23):
- <https://grok.com/news/introducing-grok-bot> (its own computer in the cloud; routines)
- <https://grok.com/guides/bot/best-practices-for-building-team-bots> (skills; routines)

**Windsurf:**
- <https://docs.windsurf.com/windsurf/cascade/memories> (redirects to `docs.devin.ai`; AGENTS.md + legacy `.windsurf/rules` as always-on rules)

### Not documented (as of 2026-12-16)

- An explicit **Windows path for the Claude Code plugin cache**. The docs give the cache root
  as `~/.claude/plugins` and state that `~/.claude` means `%USERPROFILE%\.claude` on Windows;
  the Windows cache path here follows from that, not from a literal example.
- A verbatim `extraKnownMarketplaces` example using a **`github`** source. The only verbatim
  settings example is the **`git`** source form used above; it is documented and works for a
  GitHub repo via its `.git` URL.
- Whether the **Codex IDE extension** reads the same `AGENTS.md` as the Codex CLI, and any
  Codex command that lists active instruction files.
- Whether `AGENTS.md` is read in specific **Copilot chat modes**, and the exact VS Code
  setting key that governs native `AGENTS.md` discovery (the documented, setting-free path is
  `.github/copilot-instructions.md`).
- A documented **disable/remove toggle for Windsurf rules** (remove the file instead).
- Whether **GrokBot** keeps files and running programs from one chat to the next, and
  whether its computer has a desktop or browser you can use yourself (checked 2026-12-23).
- **Cursor** docs host: `cursor.com/docs/context/rules` currently 308-redirects to a
  Grok-branded docs mirror; the quoted wording is the official Cursor content as surfaced on
  this date.
