# command-keeper — fish integration. Source this from ~/.config/fish/config.fish
# (install.sh does that for you), or run:  source command-keeper.fish
#
#   Ctrl+S  save the command you are currently typing, prompting for keywords.
#   Ctrl+R  search saved commands. Type to filter, arrows/Ctrl+P/Ctrl+N to
#           move, Enter appends the selection to your current line,
#           Ctrl+T replaces the line. Left ready to press Enter.
#
# Rebind example (put after sourcing):
#   bind \cg __ck_save_current

if status is-interactive; and command -q command-keeper
stty -ixon 2>/dev/null; or true

if not command -q ck
    alias ck='command-keeper'
end

function __ck_save_current
    set -l _ck_cmd (commandline -c)
    if test -z (string replace -ra '\s' '' -- "$_ck_cmd")
        echo
        echo "command-keeper: nothing to save — the line is empty"
        commandline -f repaint
        return
    end
    # Prompts for keywords on /dev/tty; leaves the current line untouched.
    command-keeper save "$_ck_cmd"
    commandline -f repaint
end

function __ck_search_insert
    set -l _ck_tmp (mktemp /tmp/command-keeper.XXXXXX)
    if command-keeper pick --initial-buffer (commandline -c) --output "$_ck_tmp"
        if test -s "$_ck_tmp"
            set -l _ck_mode (head -n 1 "$_ck_tmp")
            set -l _ck_cmd (tail -n +2 "$_ck_tmp" | string collect)
            set -l _ck_current (commandline -c)
            if test "$_ck_mode" = replace; or test -z (string replace -ra '\s' '' -- "$_ck_current")
                commandline -r "$_ck_cmd"
            else if string match -qr '\s$' -- "$_ck_current"
                commandline -r "$_ck_current$_ck_cmd"
            else
                commandline -r "$_ck_current $_ck_cmd"
            end
        end
    end
    rm -f "$_ck_tmp"
    commandline -f repaint
end

bind \cs __ck_save_current
bind \cr __ck_search_insert
end
