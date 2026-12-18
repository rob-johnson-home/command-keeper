#!/usr/bin/env bash
# Install command-keeper: binary -> ~/.local/bin, shell snippets ->
# ~/.config/command-keeper, and a sourced block appended to your rc file(s).
# Idempotent: re-running does not duplicate rc entries.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/command-keeper"
ADD_BASH=1 ADD_ZSH=auto ADD_FISH=auto NO_RC=0

usage() {
    cat <<'EOF'
Usage: ./install.sh [--bin-dir DIR] [--config-dir DIR]
                    [--zsh|--no-zsh] [--fish|--no-fish] [--no-rc] [-h|--help]

Installs:
  command-keeper binary  -> $XDG_BIN_HOME or ~/.local/bin
  shell snippets         -> ~/.config/command-keeper/
  a source block         -> ~/.bashrc (always, unless --no-rc),
                            ~/.zshrc / fish config.fish (if they already exist,
                            or with --zsh / --fish)
Your saved commands are NOT touched.
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --bin-dir) BIN_DIR="$2"; shift 2 ;;
        --config-dir) CONFIG_DIR="$2"; shift 2 ;;
        --zsh) ADD_ZSH=1; shift ;;
        --no-zsh) ADD_ZSH=0; shift ;;
        --fish) ADD_FISH=1; shift ;;
        --no-fish) ADD_FISH=0; shift ;;
        --no-rc) NO_RC=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "install.sh: unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

mkdir -p "$BIN_DIR" "$CONFIG_DIR"
install -m 0755 "$SCRIPT_DIR/command-keeper" "$BIN_DIR/command-keeper"
install -m 0644 "$SCRIPT_DIR/shell/command-keeper.bash" "$CONFIG_DIR/command-keeper.bash"
install -m 0644 "$SCRIPT_DIR/shell/command-keeper.zsh" "$CONFIG_DIR/command-keeper.zsh"
install -m 0644 "$SCRIPT_DIR/shell/command-keeper.fish" "$CONFIG_DIR/command-keeper.fish"
echo "installed: $BIN_DIR/command-keeper"
echo "installed: $CONFIG_DIR/command-keeper.{bash,zsh,fish}"

add_rc_block() {
    local rc_file="$1" snippet="$2" path_line="$3" line
    line="[ -f \"$CONFIG_DIR/$snippet\" ] && source \"$CONFIG_DIR/$snippet\""
    case "$snippet" in
        *.fish) line="source \"$CONFIG_DIR/$snippet\"" ;;
    esac
    mkdir -p "$(dirname "$rc_file")"
    touch "$rc_file"
    if grep -q '# >>> command-keeper >>>' "$rc_file"; then
        echo "already in: $rc_file"
        # The snippet checks `command -v command-keeper` when sourced, so the
        # PATH export must come before the source line inside the block.
        if ! grep -qF "$BIN_DIR" "$rc_file"; then
            local tmp
            tmp=$(mktemp)
            awk -v ins="$path_line" '
                /^# >>> command-keeper >>>/ { print; print ins; next }
                { print }
            ' "$rc_file" > "$tmp" && cat "$tmp" > "$rc_file"
            rm -f "$tmp"
            echo "added PATH export to: $rc_file"
        fi
        return 0
    fi
    {
        printf '\n# >>> command-keeper >>>\n'
        printf '%s\n' "$path_line"
        printf '%s\n' "$line"
        printf '# <<< command-keeper <<<\n'
    } >> "$rc_file"
    echo "added to:  $rc_file"
}

if [[ "$NO_RC" -eq 0 ]]; then
    add_rc_block "$HOME/.bashrc" "command-keeper.bash" \
        "export PATH=\"$BIN_DIR:\$PATH\""
    if [[ "$ADD_ZSH" == 1 || ( "$ADD_ZSH" == auto && -e "$HOME/.zshrc" ) ]]; then
        add_rc_block "$HOME/.zshrc" "command-keeper.zsh" \
            "export PATH=\"$BIN_DIR:\$PATH\""
    fi
    fish_config="${XDG_CONFIG_HOME:-$HOME/.config}/fish/config.fish"
    if [[ "$ADD_FISH" == 1 || ( "$ADD_FISH" == auto && -e "$fish_config" ) ]]; then
        add_rc_block "$fish_config" "command-keeper.fish" \
            "set -gx PATH \"$BIN_DIR\" \$PATH"
    fi
fi

case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
        echo
        echo "NOTE: $BIN_DIR is not on your PATH in this shell."
        if [[ "$NO_RC" -eq 0 ]]; then
            echo "The rc block exports it for new terminals; for this shell run:"
        else
            echo "Add this to your rc file:"
        fi
        echo "  export PATH=\"$BIN_DIR:\$PATH\""
        ;;
esac

cat <<EOF

Done. Open a new terminal (or run: source "$CONFIG_DIR/command-keeper.bash")

  Ctrl+S   save the command you are typing (prompts for keywords)
  Ctrl+R   search saved commands; Enter appends one to your current line

Try it:  type a command, press Ctrl+S, give it keywords, then later
press Ctrl+R, type a keyword, and press Enter — the command lands on
your line ready to run. (Ctrl+S needs "stty -ixon", which the shell
snippet sets; Ctrl+R replaces reverse history search in that shell —
see README.md to rebind.)
EOF
