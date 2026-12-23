---
name: opentradingagents-remote
description: See the opentradingagents dashboard from another device, behind a rotating access code. Use when the user wants a link to the dashboard they can open on their phone or their own computer, when your agent runs on a cloud computer (GrokBot or any other) and the user cannot open 127.0.0.1, when they ask for remote access, a tunnel, a private link or the access code, or when a remote link stopped working.
---

# See the dashboard from another device

The dashboard runs on the computer your agent uses. On that computer it is
`http://127.0.0.1:8765`, which works nowhere else. This skill gives the user a private link
they can open on another device, behind an 8-digit code that changes every 10 minutes.

The user is usually not a developer. Run every command yourself and answer in plain words.
`$CLI` below means the full command for the CLI (`python3 <repo>/bin/opentradingagents`):
write it out in every call, never store it in a shell variable.

## Hard rules

1. **Never** connect a venue, enter a key, or start live trading for the user.
2. **Never** take a key in the chat. If the user pastes one, tell them to revoke it at the
   exchange now and make a new one.
3. **Never** switch on full control or keys over the link without a clear yes in this chat to
   that exact question, asked with its risk note below. A yes to something else is not a yes.
4. **Never** point a tunnel at port 8765, and never use `--host 0.0.0.0` for this. The tunnel
   points at the remote listener (port 8766), which asks for the code on every request.
5. Send the link and the code in **two separate messages**.
6. Stop only the processes you started yourself. Write down their process IDs.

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

## Step 2: ask the two questions, one at a time

Ask the first, wait for the answer, then ask the second only if the answer was full control.

**Question 1: what may the remote link do?**

> **View and stop (recommended).** Anyone with the link and a current code can see your
> strategies, positions, balances and history, and can press Stop all trading. Stop all
> trading closes every open position at once and skips orders waiting for your approval. They
> cannot place or approve orders, change limits, resume trading, or touch keys.
>
> **Read only.** The same, without Stop all trading: nothing can be changed from the link. To stop
> trading while away, tell your agent.
>
> **Full control.** Anyone with the link and a current code can do everything the dashboard
> can: place and approve orders, send a strategy to real money, change limits, resume trading
> after a stop, and press Stop all trading, which closes every open position at once. The code changes every 10 minutes and 5 wrong tries pause code entry
> for 15 minutes, but a browser that signed in stays signed in for 12 hours: anyone who uses
> that phone or laptop in that time has the same control. All of it travels through the
> tunnel company's servers.

**Question 2 (only after "full control"): may exchange keys be entered through the link?**

> **No (recommended).** Keys can only be typed on the computer that runs the dashboard.
>
> **Yes.** A key typed into the remote page travels through the tunnel company's servers
> (for a Cloudflare quick tunnel, Cloudflare), which can technically read it. It is then
> stored on the cloud computer, not on your device.

Then apply the answers. Tightening never needs a flag; loosening does:

```
$CLI remote --access read
$CLI remote --access view                                         # from read it needs --confirm-stop
$CLI remote --access full --confirm-full                          # only after a yes to full
$CLI remote --access full --confirm-full --keys on --confirm-keys # only after a yes to both
```

`$CLI remote` shows what is in force. A change applies at once, also to browsers already
signed in.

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
2. `curl -s -o /dev/null -w "%{http_code}\n" LINK/api/state` gives 401.
3. One wrong code: `curl -s -o /dev/null -w "%{http_code}\n" -d code=00000000 LINK/login`
   gives 401. Try this once only: 5 wrong codes pause code entry for everyone for 15 minutes.
4. The right code: get it with `$CLI access-code`, then
   `curl -s -c /tmp/ota-check -o /dev/null -w "%{http_code}\n" -d code=<code> LINK/login`
   gives 303, and `curl -s -b /tmp/ota-check -o /dev/null -w "%{http_code}\n" LINK/api/state`
   gives 200.
5. Clean up: `rm /tmp/ota-check`, then `$CLI remote --end-sessions` so your own check is not
   left signed in. Never print the cookie.

If a check fails, fix it before you hand anything over.

## Step 6: hand it over

Message 1: the link, and what it may do (`says` from `$CLI remote`, in plain words).

Message 2: the code from `$CLI access-code`, and until when it works (`works_until`, in the
user's time zone). Tell them to ask you for a new code whenever they need one: it changes
every 10 minutes, and a browser that signed in stays signed in for 12 hours.

Also tell them: the page updates every few seconds; Sign out is in the top bar; a free
quick-tunnel link changes each time the tunnel starts again.

## Later

- **A new code:** `$CLI access-code`. If it shows `code_entry_paused_until`, too many wrong
  codes were tried: wait until then. Anyone already signed in keeps working.
- **Is it still running?** `$CLI remote` says `running` (true only when the remote listener
  itself answers) and the current `link`. `tunnel_running` false means the tunnel stopped while
  the dashboard kept going: the old link is dead, and `note` says to start again. It is never
  started again on its own, because a new tunnel is a new link to hand over.
- **After a restart, or when the link stops working:** run `$CLI remote`. If it is not
  running, start it again (step 3), check it again (steps 4 and 5) and send the new link: a
  quick-tunnel link changes on every start. The settings and the sign-in pause are kept, so
  full control or keys stay on after a restart: say which is in force when you send the link.
- **Sign everyone out:** `$CLI remote --end-sessions`. Codes given out before that stop working too.
- **Tighten** whenever the user asks, without asking again. **Loosen** only after asking
  again, with the risk note.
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
