# command-keeper — zsh integration. Source this from ~/.zshrc
# (install.sh does that for you), or run:  source command-keeper.zsh
#
#   Ctrl+S  save the command you are currently typing, prompting for keywords.
#   Ctrl+R  search saved commands. Type to filter, arrows/Ctrl+P/Ctrl+N to
#           move, Enter appends the selection to your current line,
#           Ctrl+T replaces the line. Left ready to press Enter.
#
# Rebind examples (put after sourcing):
#   bindkey '^G' __ck_save_current
#   bindkey '^O' __ck_search_insert

command -v command-keeper >/dev/null 2>&1 || return 0

if [[ -o interactive && -t 0 ]]; then
    stty -ixon 2>/dev/null || true
fi

if ! command -v ck >/dev/null 2>&1; then
    alias ck='command-keeper'
fi

__ck_save_current() {
    local _ck_cmd="$BUFFER"
    if [[ -z "${_ck_cmd//[[:space:]]/}" ]]; then
        zle -M "command-keeper: nothing to save — the line is empty"
        return 0
    fi
    # Prompts for keywords on /dev/tty; leaves $BUFFER untouched.
    command-keeper save "$_ck_cmd"
    zle reset-prompt
}

__ck_search_insert() {
    local _ck_tmp _ck_mode _ck_cmd
    _ck_tmp=$(mktemp "${TMPDIR:-/tmp}/command-keeper.XXXXXX") || return 0
    if command-keeper pick --initial-buffer "$BUFFER" --output "$_ck_tmp"; then
        if [[ -s "$_ck_tmp" ]]; then
            _ck_mode=$(head -n 1 "$_ck_tmp")
            _ck_cmd=$(tail -n +2 "$_ck_tmp")
            if [[ "$_ck_mode" == "replace" || -z "${BUFFER//[[:space:]]/}" ]]; then
                BUFFER="$_ck_cmd"
            elif [[ "$BUFFER" == *[[:space:]] ]]; then
                BUFFER+="$_ck_cmd"
            else
                BUFFER+=" $_ck_cmd"
            fi
            CURSOR=${#BUFFER}
        fi
    fi
    rm -f "$_ck_tmp"
    zle reset-prompt
}

zle -N __ck_save_current
zle -N __ck_search_insert
bindkey '^S' __ck_save_current
bindkey '^R' __ck_search_insert
