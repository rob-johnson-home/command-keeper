#!/usr/bin/env bash
# Remove command-keeper. Your saved commands are kept unless --purge is given.
set -euo pipefail

BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/command-keeper"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/command-keeper"
PURGE=0 YES=0

usage() {
    cat <<'EOF'
Usage: ./uninstall.sh [--bin-dir DIR] [--config-dir DIR] [--data-dir DIR]
                      [--purge] [--yes]

Removes the binary, the shell snippets, and the command-keeper block from
your rc file(s). Saved commands are kept unless --purge is given (asks for
confirmation unless --yes).
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --bin-dir) BIN_DIR="$2"; shift 2 ;;
        --config-dir) CONFIG_DIR="$2"; shift 2 ;;
        --data-dir) DATA_DIR="$2"; shift 2 ;;
        --purge) PURGE=1; shift ;;
        --yes|-y) YES=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "uninstall.sh: unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

strip_rc_block() {
    local rc_file="$1"
    [[ -e "$rc_file" ]] || return 0
    local tmp
    tmp=$(mktemp)
    # Drop the '# >>> command-keeper >>>' ... '# <<< command-keeper <<<' block.
    awk '
        /^# >>> command-keeper >>>/ { skip=1; next }
        /^# <<< command-keeper <<</  { skip=0; next }
        !skip { print }
    ' "$rc_file" > "$tmp"
    if ! cmp -s "$rc_file" "$tmp"; then
        cat "$tmp" > "$rc_file"
        echo "removed rc block from: $rc_file"
    fi
    rm -f "$tmp"
}

strip_rc_block "$HOME/.bashrc"
strip_rc_block "$HOME/.zshrc"
strip_rc_block "${XDG_CONFIG_HOME:-$HOME/.config}/fish/config.fish"

rm -f "$BIN_DIR/command-keeper"
rm -f "$CONFIG_DIR/command-keeper.bash" "$CONFIG_DIR/command-keeper.zsh" \
      "$CONFIG_DIR/command-keeper.fish"
rmdir "$CONFIG_DIR" 2>/dev/null || true
echo "removed: $BIN_DIR/command-keeper and shell snippets in $CONFIG_DIR"

if [[ "$PURGE" -eq 1 ]]; then
    do_purge=0
    if [[ "$YES" -eq 1 ]]; then
        do_purge=1
    elif [[ -t 0 ]]; then
        printf 'Delete all saved commands in %s? [y/N] ' "$DATA_DIR"
        read -r reply || reply=""
        case "$reply" in y|Y|yes|YES) do_purge=1 ;; esac
    else
        echo "uninstall.sh: --purge needs --yes when not attached to a terminal" >&2
        exit 2
    fi
    if [[ "$do_purge" -eq 1 ]]; then
        rm -rf "$DATA_DIR"
        echo "purged saved commands: $DATA_DIR"
    else
        echo "kept saved commands in: $DATA_DIR"
    fi
else
    echo "kept saved commands in: $DATA_DIR (use --purge to delete them)"
fi

echo "Done. Open a new terminal to get the old key bindings back."
