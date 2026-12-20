#!/bin/sh
set -eu

header='// Built from cmux-agent-chats/sidebars/src by build.sh. Edit there, not here.'
install_dir=${CMUX_SIDEBARS_DIR:-"$HOME/.config/cmux/sidebars"}
case $install_dir in
    /*) ;;
    *) install_dir=$PWD/$install_dir ;;
esac
src_dir=$(CDPATH= cd -- "$(dirname -- "$0")/src" && pwd)
outputs='chats-inbox.js chats-projects.js chats-compact.js chat-details.js chats-details.js'
force=false
dry_run=false
uninstall=false
reload=true

for arg do
    case $arg in
        --force) force=true ;;
        --dry-run) dry_run=true ;;
        --uninstall) uninstall=true ;;
        --no-reload) reload=false ;;
        -h|--help)
            printf 'Usage: %s [--force] [--dry-run] [--uninstall] [--no-reload]\n' "$0"
            exit 0
            ;;
        *)
            printf 'Unknown option: %s\n' "$arg" >&2
            exit 2
            ;;
    esac
done

reload_sidebars() {
    "$reload" || return 0
    if command -v cmux >/dev/null 2>&1; then
        cmux sidebar reload || printf 'cmux refused the reload. Run `cmux sidebar reload` in a cmux tab.\n' >&2
    else
        printf 'cmux is not on PATH. Run `cmux sidebar reload` in a cmux tab.\n'
    fi
}

is_built_file() {
    [ ! -L "$1" ] && [ -f "$1" ] &&
        IFS= read -r first_line < "$1" && [ "$first_line" = "$header" ]
}

if "$uninstall"; then
    for name in $outputs; do
        target=$install_dir/$name
        if is_built_file "$target"; then
            if "$dry_run"; then
                printf 'Would remove %s\n' "$target"
            else
                rm -- "$target"
            fi
        fi
    done
    "$dry_run" || reload_sidebars
    exit 0
fi

# Check every destination before writing any of them.
for name in $outputs; do
    target=$install_dir/$name
    if [ -d "$target" ]; then
        printf 'Refusing to replace directory %s\n' "$target" >&2
        exit 1
    fi
    if [ -e "$target" ] || [ -L "$target" ]; then
        if ! "$force" && ! is_built_file "$target"; then
            printf 'Refusing to overwrite %s: it was not installed by this build. Use --force to replace it.\n' "$target" >&2
            exit 1
        fi
    fi
done

if "$dry_run"; then
    for name in $outputs; do
        printf 'Would write %s\n' "$install_dir/$name"
    done
    exit 0
fi

mkdir -p -- "$install_dir"
staging_dir=$(mktemp -d "$install_dir/.cmux-agent-chats.XXXXXXXX")
cleanup() {
    for name in $outputs; do
        rm -f -- "$staging_dir/$name"
    done
    rmdir -- "$staging_dir"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

for name in $outputs; do
    {
        printf '%s\n' "$header"
        cat "$src_dir/lib.js"
        printf '\n'
        if [ "$name" = chats-details.js ]; then
            printf 'const IN_LEFT = true;\n'
            cat "$src_dir/chat-details.js"
        else
            cat "$src_dir/$name"
        fi
    } > "$staging_dir/$name"
done
for name in $outputs; do
    mv -f -- "$staging_dir/$name" "$install_dir/$name"
done

reload_sidebars

