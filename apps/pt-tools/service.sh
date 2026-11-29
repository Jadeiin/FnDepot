binary="$payload/pt-tools"

start_service() {
    data="$TRIM_PKGVAR/data"
    home_dir="$TRIM_PKGVAR/home"
    credentials="$TRIM_PKGETC/credentials"

    mkdir -p "$data" "$home_dir" || return 1
    # Point the upstream ~/.pt-tools directory at persistent package data.
    if [ ! -e "$home_dir/.pt-tools" ] && [ ! -L "$home_dir/.pt-tools" ]; then
        ln -s ../data "$home_dir/.pt-tools" || return 1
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

    cd "$payload" || return 1
    launch web --host 0.0.0.0 --port "${TRIM_SERVICE_PORT:-8080}"
}
