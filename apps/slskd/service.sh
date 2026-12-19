binary="$payload/slskd"

start_service() {
    credentials="$TRIM_PKGETC/credentials"
    if [ ! -r "$credentials" ]; then
        fail '请先在应用设置中填写 slskd 和 Soulseek 的登录信息。'
    fi
    {
        IFS= read -r SLSKD_USERNAME &&
        IFS= read -r SLSKD_PASSWORD &&
        IFS= read -r SLSKD_SLSK_USERNAME &&
        IFS= read -r SLSKD_SLSK_PASSWORD
    } < "$credentials" || fail 'slskd 登录配置不完整，请在应用设置中重新保存。'
    export SLSKD_USERNAME SLSKD_PASSWORD SLSKD_SLSK_USERNAME SLSKD_SLSK_PASSWORD

    bundle_dir="$TRIM_PKGVAR/.dotnet-bundle"
    home_dir="$TRIM_PKGVAR/home"
    tmp_dir="$TRIM_PKGVAR/tmp"
    mkdir -p "$bundle_dir" "$home_dir" "$tmp_dir" || return 1
    chmod 700 "$bundle_dir" || return 1
    export DOTNET_BUNDLE_EXTRACT_BASE_DIR="$bundle_dir"
    export HOME="$home_dir"
    export TMPDIR="$tmp_dir"
    export DOTNET_EnableDiagnostics=0

    cd "$payload" || return 1
    launch --app-dir "$TRIM_PKGVAR" \
        --http-port "${TRIM_SERVICE_PORT:-5030}" \
        --http-ip-address 0.0.0.0 \
        --no-https
}
