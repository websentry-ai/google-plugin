# Review guide for this repo

House rules for AI reviewers (the PR review bot, Claude, Cursor and the like). Neither plugin ships this file: each
plugin installs from its own folder.

## Sync PRs (`sync/setup-*` branches)

The `sync-hooks` workflow opens these when Unbound's Antigravity hook changes in `websentry-ai/setup`. It copies
`antigravity/hooks/unbound.py` and `setup.py` into `antigravity-plugin/vendor/`, removes their runtime downloads with
`scripts/strip_downloads.py` and raises the plugin's patch version. The sync never fails because setup changed, so
this review is the check. The people who change setup don't know Google's plugin rules; flag what breaks them.

Read the whole `vendor/` diff. For each finding, give the line and what to do. Check for:

1. **Runtime downloads.** Google rejects a plugin that fetches and runs code. Any download, `install.sh`,
   `install.ps1`, `raw.githubusercontent.com`, or code that writes a file and then runs it, is a blocker.
2. **Strip notes.** The PR body lists anything the strip couldn't find or remove. Each note is a blocker until
   `scripts/strip_downloads.py` is updated for it.
3. **New imports.** Any module outside Python's standard library is a blocker: the plugin ships no dependencies.
4. **New process, network or exec calls.** `subprocess`, `os.system`, `exec`, `eval`, sockets, `urllib`, `curl` and the
   like. A call to Unbound's own APIs is fine; anything else needs a reason.
5. **New URLs.** Only `getunbound.ai` hosts are expected. Any other host is a finding.
6. **Broken code.** The files must compile, and the hook must not read a name that the strip removed (an undefined
   name). `login.py` in `antigravity-plugin/skills/unbound-login/` loads `vendor/setup.py`: the functions it calls must
   still exist.
7. **Anything else Google's plugin review would object to**: reading files outside the hook's job, sending prompt or
   file contents anywhere but Unbound, or turning off the user's consent.

End the review with a score from 1 to 5 (5: safe to merge as is) and a list of what needs attention. If nothing does,
say so.

## Every other PR

- Keep it simple. The standard path only; no code for unlikely edge cases.
- The plugin downloads nothing at runtime and holds no keys or secrets.
- `vendor/` is never edited by hand. Change `scripts/strip_downloads.py` and run `python3 scripts/sync_hooks.py`.
- Each plugin's `LICENSE` matches the root `LICENSE`.
