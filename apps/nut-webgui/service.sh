binary="$payload/nut_webgui"

start_service() {
    export PATH="${PATH:+$PATH:}/usr/bin:/bin"
    credentials="$TRIM_PKGETC/credentials"
    users_file="$TRIM_PKGETC/users.toml"
    key_file="$TRIM_PKGVAR/server.key"

    if [ ! -r "$credentials" ] || [ ! -r "$users_file" ]; then
        fail '请先在应用设置中填写 NUT 连接和管理员账号信息。'
    fi
    {
        IFS= read -r upsd_address &&
        IFS= read -r upsd_port &&
        IFS= read -r upsd_user &&
        IFS= read -r upsd_password
    } < "$credentials" || fail 'NUT 连接配置不完整，请在应用设置中重新保存。'

    mkdir -p "$TRIM_PKGVAR" || return 1
    if [ ! -s "$key_file" ]; then
        (
            umask 077
            head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$key_file"
        ) || return 1
        chmod 600 "$key_file" || return 1
    fi
    [ -s "$key_file" ] || fail '无法生成会话密钥。'

    export NUTWG__UPSD__ADDRESS="$upsd_address"
    export NUTWG__UPSD__PORT="$upsd_port"
    if [ -n "$upsd_user" ]; then
        export NUTWG__UPSD__USERNAME="$upsd_user"
        export NUTWG__UPSD__PASSWORD="$upsd_password"
    else
        unset NUTWG__UPSD__USERNAME NUTWG__UPSD__PASSWORD
    fi

    cd "$payload" || return 1
    launch --listen 0.0.0.0 --port "${TRIM_SERVICE_PORT:-9000}" \
        --with-auth "$users_file" --allow-env --server-key-file "$key_file"
}
