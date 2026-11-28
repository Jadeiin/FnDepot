binary="$payload/pt-tools"

reset_applied() {
    case "$1" in
        ''|*[!0-9]*) return 1 ;;
    esac
    [ -r "$log_file" ] || return 1
    # pt-tools logs admin_reset with the user only after UpdateAdminPassword succeeds.
    tab=$(printf '\t')
    tail -c "+$1" "$log_file" | grep -Eq "${tab}admin_reset${tab}\{\"user\":[[:space:]]*\"admin\"\}$"
}

start_service() {
    data="$TRIM_PKGVAR/data"
    home_dir="$TRIM_PKGVAR/home"
    credentials="$TRIM_PKGETC/credentials"

    mkdir -p "$data" "$home_dir" || return 1
    # Point the upstream ~/.pt-tools directory at persistent package data.
    if [ ! -e "$home_dir/.pt-tools" ] && [ ! -L "$home_dir/.pt-tools" ]; then
        ln -s "$data" "$home_dir/.pt-tools" || return 1
    fi
    if [ ! -r "$credentials" ]; then
        fail '找不到管理员密码配置，请重新安装并在安装向导中设置密码。'
    fi
    {
        IFS= read -r PT_ADMIN_PASS
    } < "$credentials" || fail '管理员密码配置不完整，请重新安装并在安装向导中设置密码。'

    export HOME="$home_dir"
    export PT_ADMIN_USER=admin
    export PT_ADMIN_PASS

    reset_file="$TRIM_PKGETC/reset_admin"
    reset_offset=
    unset PT_ADMIN_RESET
    if [ -f "$reset_file" ]; then
        if IFS= read -r previous_offset < "$reset_file" && reset_applied "$previous_offset"; then
            rm -f "$reset_file" || return 1
        else
            log_size=0
            if [ -f "$log_file" ]; then
                log_size=$(wc -c < "$log_file") || return 1
            fi
            reset_offset=$((log_size + 1))
            # Keep the offset so a slow start can be acknowledged on the next start.
            printf '%s\n' "$reset_offset" > "$reset_file" || return 1
            export PT_ADMIN_RESET=1 PT_TOOLS_LOG_CONSOLE=true PT_TOOLS_LOG_LEVEL=info
        fi
    fi

    cd "$payload" || return 1
    launch web --host 0.0.0.0 --port "${TRIM_SERVICE_PORT:-8080}" || return 1
    if [ -n "$reset_offset" ]; then
        for attempt in 1 2 3 4 5; do
            sleep 1
            if reset_applied "$reset_offset"; then
                rm -f "$reset_file" || return 1
                break
            fi
            running || break
        done
    fi
    return 0
}
