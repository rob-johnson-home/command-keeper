# command-keeper

Save the commands you type, organise them with keywords, and recall them
with a keypress — without losing what you were in the middle of typing.

No dependencies beyond Python 3 (standard library only).

## The two keys

| Key | What it does |
| --- | --- |
| **Ctrl+S** | Save the command currently on your line. It asks for keywords (pre-filled with suggestions you can accept with Enter, edit, or clear with `-`). Your line stays exactly as it was, ready to run or edit. |
| **Ctrl+R** | Open the search picker. Type to filter your saved commands, ↑/↓ (or Ctrl+P/Ctrl+N) to move, then: **Enter appends** the selection to your current line, **Ctrl+T replaces** the line with it, **Esc cancels**. The result is left on your command line, ready to press Enter and run. |

Example: type `sudo `, press Ctrl+R, type `restart nginx`, press Enter —
your line now reads `sudo systemctl restart nginx`, ready to run.

Inside the picker: Ctrl+U clears the search text, Ctrl+W deletes a word,
and Ctrl+S saves the text you typed as a new command (handy when a search
finds nothing).

> Bash/Zsh notes: Ctrl+S needs `stty -ixon` (the shell snippet sets it) or
> the terminal will freeze instead. Ctrl+R replaces the shell's reverse
> history search while the snippet is loaded — see *Rebinding* below to
> restore it and use a different key for the picker.

## Install

```sh
./install.sh
```

This copies the `command-keeper` program to `~/.local/bin`, the shell
snippets to `~/.config/command-keeper/`, and adds a source block to your
`~/.bashrc` (plus `~/.zshrc` / fish config if those files already exist;
force with `--zsh` / `--fish`, or skip rc edits with `--no-rc`).
Then open a new terminal — or `source ~/.config/command-keeper/command-keeper.bash`.

To try it in the current shell without installing:

```sh
export PATH="$PWD:$PATH"
source shell/command-keeper.bash
```

`./uninstall.sh` removes the program, snippets and rc block. Your saved
commands are kept unless you pass `--purge`.

## Organising from the command line

Everything the keys can do is also available as `command-keeper` (short
alias: `ck`):

```sh
ck save "docker compose up -d" --keywords docker,compose   # save manually
ck save "git commit -am wip" --auto-keywords                # keywords: git, commit
ck list                                                     # everything, with #ids
ck list --keyword docker                                    # filter by keyword
ck search restart nginx                                     # ranked matches
ck keywords                                                 # keywords with counts
ck tag 4 monitoring,prod                                    # add keywords to #4
ck untag 4 prod                                             # remove a keyword
ck rename-keyword prod production                           # rename everywhere
ck edit 4                                                   # open $EDITOR
ck show 4
ck delete 4                                                 # asks first; --yes to skip
ck delete --keyword scratch                                 # delete by keyword
ck stats
ck export backup.json                                       # JSON out…
ck import backup.json                                       # …merges on the way back in
ck pick docker                                              # interactive picker to stdout
```

Saved commands that are saved again (same text) merge their keywords
instead of duplicating.

Keyword search is ranked: an exact keyword match beats a match in the
command text, and all typed words must match (fuzzy subsequence matching
also works, so `dps` finds `docker ps`).

## Where things are stored

- Commands: `$XDG_DATA_HOME/command-keeper/commands.json`
  (default `~/.local/share/command-keeper/commands.json`), written
  atomically with `0600` permissions. Override with the
  `COMMAND_KEEPER_FILE` / `COMMAND_KEEPER_HOME` environment variables or
  the global `--store PATH` option.
- Nothing leaves your machine; there is no sync and no telemetry.

## Rebinding the keys

Add lines like these to your rc file *after* the command-keeper source line:

```sh
# bash
bind -x '"\C-g": __ck_save_current'     # save on Ctrl+G
bind -x '"\C-o": __ck_search_insert'    # picker on Ctrl+O…
bind '"\C-r": reverse-search-history'   # …and give Ctrl+R back to history search
```

```sh
# zsh
bindkey '^G' __ck_save_current
bindkey '^O' __ck_search_insert
```

```fish
bind \cg __ck_save_current
bind \co __ck_search_insert
```

## Development

```sh
python3 -m unittest discover -s tests -v
```

The suite covers storage, keyword handling, search ranking, the CLI, the
installer, and — in a real pseudo-terminal — drives interactive Bash
through the Ctrl+S save prompt and the Ctrl+R picker (append, replace,
cancel). Bash behaviour is the tested path; the zsh and fish snippets
implement the same widgets and are included on a best-effort basis
(neither shell was available in the development environment).

## Files

| Path | What |
| --- | --- |
| `command-keeper` | The program (single-file Python, stdlib only) |
| `shell/command-keeper.bash` · `.zsh` · `.fish` | Ctrl+S / Ctrl+R widgets |
| `install.sh` · `uninstall.sh` | Installer / remover |
| `tests/` | Unit tests, CLI tests, PTY widget tests |
