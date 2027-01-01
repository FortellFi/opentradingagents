---
name: opentradingagents-remote
description: See the opentradingagents dashboard from another device, behind a rotating access code. Use when the user wants a link to the dashboard they can open on their phone or their own computer, when your agent runs on a cloud computer (GrokBot or any other) and the user cannot open 127.0.0.1, when they ask for remote access, a tunnel, a private link or the access code, or when a remote link stopped working.
---

# See the dashboard from another device

The dashboard runs on the computer your agent uses. On that computer it is
`http://127.0.0.1:8765`, which works nowhere else. This skill gives the user a private link
they can open on another device, behind a 10-digit code that changes every 10 minutes.

The user is usually not a developer. Run every command yourself and answer in plain words.
`$CLI` below means the full command for the CLI (`python3 <repo>/bin/opentradingagents`):
write it out in every call, never store it in a shell variable.

## Hard rules

1. **Never** connect a venue, enter a key, or start live trading for the user.
2. **Never** take a key in the chat. If the user pastes one, tell them to revoke it at the
   exchange now and make a new one.
3. **Never** ask for, accept or repeat the user's remote passphrase, and never set or clear it.
   If they paste it in the chat, tell them it is no longer private and to change it on their
   dashboard page now.
4. **Never** sign in to the remote link yourself, and never raise what it may do. Only the user
   raises it, on their own dashboard page, with their passphrase. A yes in the chat is not enough,
   and no command can do it. Lowering is always allowed, and you may do it when they ask.
5. **Never** point a tunnel at port 8765, and never use `--host 0.0.0.0` for this. The tunnel
   points at the remote listener (port 8766), which asks for the code on every request.
6. Send the link and the code in **two separate messages**.
7. Stop only the processes you started yourself. Write down their process IDs.

## Step 1: install and check

1. `python3 --version` must say 3.9 or newer.
2. If the repo is not there yet: `git clone https://github.com/FortellFi/opentradingagents.git`.
3. Say who is acting, once: `$CLI agent --set <your name>` (for example `grokbot`). Where
   that command is not there yet, put `export OPENTRADINGAGENTS_AGENT=<your name>` in front
   of each command instead.
4. `$CLI validate` must pass.
5. `cloudflared --version`. If it answers, the dashboard starts the tunnel itself. If it does
   not, it may still be on this computer without being on PATH. The dashboard looks in the usual
   install folders by itself; look for a copy anywhere else with
   `find ~ /opt /tmp -name "cloudflared*" -type f 2>/dev/null`. Use one only if you know it came
   from Cloudflare (you or the user put it there): `<its full path> --version` must answer, then
   add `--cloudflared <its full path>` in step 3. If there is none, tell the user in one
   sentence and ask which they prefer: install cloudflared from Cloudflare's own downloads page,
   use a private network such as Tailscale, or use another HTTPS tunnel they trust. Install
   nothing without their yes.

## Step 2: ask what the link may do, then tell them how to set it

The link starts **read only**. Ask which level the user wants, with these notes, and wait:

> **Read only (the start).** Anyone with the link and a current code can see your strategies,
> positions, balances and history. Nothing can be changed from the link. To stop trading while
> away, tell your agent.
>
> **View and stop.** The same, and anyone signed in can press Stop all trading. Stop all trading
> closes every open position at once and skips orders waiting for your approval. They can also press
> Stop new trades, which opens nothing new and keeps open positions running. They cannot place or
> approve orders, change limits, resume trading, allow new trades again, or touch keys.
>
> **Full control.** A browser where you entered your passphrase can do everything the dashboard
> can: place and approve orders, send a strategy to real money, change limits, resume trading or
> allow new trades after a stop, re-measure a loss floor, and press Stop all trading, which closes every open position at once. A browser
> that only entered the code still gets view and stop at most. A browser that signed in stays
> signed in for 12 hours: anyone who uses that phone or laptop in that time has the same
> control. All of it travels through the tunnel company's servers. The chat with your agent is not on
> the link at any level: it stays on the computer that runs the dashboard.
>
> **Keys over the link (only with full control).** A key typed into the remote page travels
> through the tunnel company's servers (for a Cloudflare quick tunnel, Cloudflare), which can
> technically read it. It is then stored on this computer, not on your device. Safer: keys
> only on the computer that runs the dashboard.

If they want more than read only, tell them how to do it themselves. Do not do it for them:

> On the computer that runs the dashboard, open `http://127.0.0.1:8765` and press **Manage** on the
> "Remote access is on" banner at the top. There, set a passphrase that only you know (at least 12
> characters, typed twice), then pick the level you want and raise the link with it. After that,
> open the link on your other device, sign in with the code, press **Manage** in the top bar and
> use **Unlock full control** with the same passphrase. Never send me the passphrase.

The first passphrase can be set only there, on that computer's own page: not over the link, and by
no command. Otherwise someone else with the link and a code, or an agent, could set one before the
user does. Never open that page to do it for them, and never call its endpoints yourself.

If the dashboard runs on a cloud computer, the user needs a way to that computer's own page: its
desktop or browser, if it has one, or an SSH tunnel from their own computer
(`ssh -L 8765:127.0.0.1:8765 <that computer>`, then `http://127.0.0.1:8765` in their own browser).
With neither, the link stays read only. Say so plainly, and offer what you can do for them:
report the status, and stop trading when they ask.

To lower it whenever they ask, without asking again (one command each):

```
$CLI remote --keys off           # no keys over the link
$CLI remote --access view        # view and stop
$CLI remote --access read        # read only
```

`$CLI remote` shows what is in force (`says`), what a new sign-in gets (`new_sign_in_gets`), and
whether a passphrase is set and when. A lower level applies at once, also to browsers already
signed in, and ends every unlock. The command line cannot raise it: it refuses and says where the
user does it. If `rights_note` says config.yaml asks for more than was approved, read it to the
user: only what they approved on the page is in force.

## Step 3: start remote access

Start it in the background, with its output in a log file, and write down the process ID:

```
nohup $CLI dashboard --remote > ~/ota-dashboard.log 2>&1 &
echo $!
```

With your own tunnel or private network instead of cloudflared, it must give an HTTPS address
and forward it to `http://127.0.0.1:8766`, then add `--public-host <the host name it gives
you>`. Plain http or the computer's network IP will not work: the sign-in cookie is sent only
over HTTPS, and the listener answers only on this computer. With Tailscale,
`tailscale serve --bg 8766` does this once HTTPS certificates are on for the tailnet (check
Tailscale's own serve docs for the current syntax); `tailscale serve reset` turns it off.

Wait for the first line of the log before you go on. With cloudflared it can take up to about
a minute, because a tunnel that does not connect is tried a second time another way. The local
dashboard answers all that time. The first line of the log is JSON. `remote.link` is the public
link; `remote.note` explains any problem in one sentence. The log never holds the code, or what
the link may do, because that can change later: `$CLI remote` always says what is in force now.

If the log says `already_running`, a dashboard without remote access is running already.
Stop that one only if you started it, then start again with `--remote`.

## Step 4: check it on this computer

```
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8765/api/state   # 200: the dashboard runs
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8766/api/state   # 401: the code is asked for
```

## Step 5: check it from outside, through the link

Use the public link (`LINK` below means it written out). A brand new quick-tunnel link often
does not open at once: Cloudflare has to publish its name first, which takes seconds on a good
day and several minutes on a bad one (cloudflare/cloudflared issue 1835). If the name is not
found, wait and try again every 20 seconds for up to 15 minutes. Do not restart meanwhile: that
makes a new link and the wait starts over. Never send the user a link you have not opened.

1. `curl -s LINK/ | grep -c "Enter your access code"` gives 1: only the code page shows.
2. `curl -s -o /dev/null -w "%{http_code}\n" LINK/api/state` gives 401: nothing without a session.

That is the whole check. Do not sign in, do not keep a cookie, and do not try a wrong code: wrong
codes slow down code entry for new browsers, which could hold up the user's own first sign-in.

If a check fails, fix it before you hand anything over.

## Step 6: hand it over

Message 1: the link, and what it may do (`says` from `$CLI remote`, in plain words).

Message 2: the code from `$CLI access-code`, and until when it works (`works_until`, in the
user's time zone). It has 10 digits. Tell them to ask you for a new code whenever they need one:
it changes every 10 minutes, and a browser that signed in stays signed in for 12 hours. If they
want more than read only, remind them that they first set their own passphrase on the page of the
computer that runs the dashboard, and raise it there.

Also tell them: the page updates every few seconds; Sign out is in the top bar; a free
quick-tunnel link changes each time the tunnel starts again.

## Later

- **A new code:** `$CLI access-code`. If it shows `new_browsers_wait_seconds`, someone tried wrong
  codes: a browser that never signed in here waits that long between tries. A browser that signed
  in before, and anyone already signed in, is not held up. If strangers keep at it, the link has
  leaked: start the tunnel again for a new link (step 3).
- **Is it still running?** `$CLI remote` says `running` (true only when the remote listener
  itself answers) and the current `link`. `tunnel_running` false means the tunnel stopped while
  the dashboard kept going: the old link is dead, and `note` says to start again. It is never
  started again on its own, because a new tunnel is a new link to hand over. The tunnel always
  stops when the dashboard stops, also when the dashboard is killed.
- **After a restart, or when the link stops working:** run `$CLI remote`. If it is not
  running, start it again (step 3), check it again (steps 4 and 5) and send the new link: a
  quick-tunnel link changes on every start. What was approved and the passphrase are kept, so say
  which level is in force when you send the link. Unlocks end with the dashboard: the user enters
  their passphrase again in each browser.
- **Sign everyone out:** `$CLI remote --end-sessions`. Codes given out before that stop working too.
- **Lower** whenever the user asks, without asking again. Never raise: the user does that on the page.
- **A passphrase the user did not set:** `$CLI remote` and the code page show when it was set. If
  the user did not set it then, or forgot theirs, they clear it themselves on the page of the
  computer that runs the dashboard: **Manage**, then **Clear passphrase**. That makes the link read
  only with keys off, and signs everyone out. They set a new one in the same place. No command
  clears it. You can run `$CLI remote --access read` and `$CLI remote --end-sessions` at once.
- **Stop remote access:** stop the dashboard process you started, then start it again
  without `--remote` if the user still wants it on this computer.

## Exchange keys on a cloud computer

Never in the chat, in any case. Safest first:

1. **Keep live trading on the user's own computer.** Use the cloud computer for watching and
   paper only.
2. **Type the key into the dashboard on the cloud computer itself**, in its own desktop or
   browser if it has one (`http://127.0.0.1:8765` there). The key then never crosses the
   tunnel or the chat.
3. **Through the remote link**, only if keys over the link were switched on. The tunnel
   company can technically see the key on the way.

In every case the key is **stored on the cloud computer**, in an owner-only file (there is
no Keychain there). So tell the user to make a trade-only key: withdrawals off, an IP
allow-list where the exchange offers one, and revoke it when they are done.
