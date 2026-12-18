# command-keeper — bash integration. Source this from ~/.bashrc
# (install.sh does that for you), or run:  source command-keeper.bash
#
#   Ctrl+S  save the command you are currently typing, prompting for keywords.
#           The line stays put, so you can still press Enter and run it.
#   Ctrl+R  search saved commands. Type to filter, arrows/Ctrl+P/Ctrl+N to
#           move, Enter appends the selection to your current line (so
#           "echo " + a recalled command works), Ctrl+T replaces the line.
#           The result is left on your command line ready to press Enter.
#
# Rebind examples (put after sourcing):
#   bind -x '"\C-g": __ck_save_current'    # save on Ctrl+G instead of Ctrl+S
#   bind -x '"\C-o": __ck_search_insert'   # search on Ctrl+O, keep Ctrl+R history search

command -v command-keeper >/dev/null 2>&1 || return 0

# Ctrl+S only reaches bash if terminal flow control (XON/XOFF) is off:
if [[ $- == *i* && -t 0 ]]; then
    stty -ixon 2>/dev/null || true
fi

if ! command -v ck >/dev/null 2>&1; then
    alias ck='command-keeper'
fi

__ck_save_current() {
    local _ck_cmd="$READLINE_LINE"
    if [[ -z "${_ck_cmd//[[:space:]]/}" ]]; then
        printf '\ncommand-keeper: nothing to save — the line is empty\n'
        return 0
    fi
    # Prompts for keywords on /dev/tty; leaves READLINE_LINE untouched.
    command-keeper save "$_ck_cmd"
}

__ck_search_insert() {
    local _ck_tmp _ck_mode _ck_cmd
    _ck_tmp=$(mktemp "${TMPDIR:-/tmp}/command-keeper.XXXXXX") || return 0
    if command-keeper pick --initial-buffer "$READLINE_LINE" --output "$_ck_tmp"; then
        if [[ -s "$_ck_tmp" ]]; then
            IFS= read -r _ck_mode < "$_ck_tmp"
            _ck_cmd=$(tail -n +2 "$_ck_tmp")
            if [[ "$_ck_mode" == "replace" || -z "${READLINE_LINE//[[:space:]]/}" ]]; then
                READLINE_LINE="$_ck_cmd"
            elif [[ "$READLINE_LINE" == *[[:space:]] ]]; then
                READLINE_LINE+="$_ck_cmd"
            else
                READLINE_LINE+=" $_ck_cmd"
            fi
            READLINE_POINT=${#READLINE_LINE}
        fi
    fi
    rm -f "$_ck_tmp"
}

bind -x '"\C-s": __ck_save_current'
bind -x '"\C-r": __ck_search_insert'
