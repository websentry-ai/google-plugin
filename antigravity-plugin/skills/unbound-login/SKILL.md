---
name: unbound-login
description: "Sign this machine in to Unbound so the plugin's hooks check commands, file edits and MCP calls against the organization's policies. Use when the user runs /unbound-login or asks to sign in to Unbound."
---

# Sign in to Unbound

1. Run `python3 login.py` from this skill's folder, as a background command, outside the terminal sandbox: it
   saves the sign-in to `~/.unbound` and reaches the Unbound console, and the sandbox blocks both. If it prints that
   it can't write `~/.unbound`, request to run it outside the sandbox and run it again. Add `--domain <host>` only if the user
   gives their Unbound console address; the default is `gateway.getunbound.ai`. The script accepts only
   getunbound.ai addresses. If the user's console is outside getunbound.ai, tell them to run `login.py` themselves
   in a terminal and stop.
2. The script opens the Unbound console in the browser and prints the sign-in link. Show the user the link and ask
   them to sign in there. The script waits up to 5 minutes.
3. When the script exits, tell the user what it printed. Never print, read or repeat the contents of
   `~/.unbound/config.json`: it holds the user's Unbound key.

Unbound's checks start with the next tool call. No restart is needed.
