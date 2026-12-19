binary="$payload/Kavita"

start_service() {
    config="$TRIM_PKGVAR/config"
    runtime="$TRIM_PKGTMP/kavita-runtime"
    template=
    # Kavita starts uname by name while initializing its OS information.
    export PATH="${PATH:+$PATH:}/usr/bin:/bin"

    mkdir -p "$config" || return 1

    for candidate in "$payload/appsettings-init.json" "$payload/config/appsettings-init.json"; do
        if [ -f "$candidate" ]; then
            template="$candidate"
            break
        fi
    done

    if [ ! -f "$config/appsettings.json" ]; then
        if [ -f "$config/appsettings-init.json" ]; then
            mv "$config/appsettings-init.json" "$config/appsettings.json" || return 1
        else
            [ -n "$template" ] || fail '缺少 Kavita 初始化配置文件 appsettings-init.json。'
            cp "$template" "$config/appsettings.json" || return 1
        fi
    fi

    # Kavita v0.9.2 ListenAnyIP with empty IpAddresses binds [::]:5000 (public IPv6).
    # Default to IPv4-only 0.0.0.0 while keeping any explicit custom user value.
    sed -i \
        -e 's/"IpAddresses"[[:space:]]*:[[:space:]]*""/"IpAddresses": "0.0.0.0"/' \
        -e 's/"IpAddresses"[[:space:]]*:[[:space:]]*"0\.0\.0\.0,::"/"IpAddresses": "0.0.0.0"/' \
        "$config/appsettings.json" || return 1

    # Kavita loads its assets and writable config relative to its working directory.
    rm -rf "$runtime" || return 1
    mkdir "$runtime" || return 1
    for asset in "$payload"/*; do
        case "${asset##*/}" in
            config|appsettings-init.json) continue ;;
        esac
        ln -s "$asset" "$runtime/${asset##*/}" || return 1
    done
    ln -s "$config" "$runtime/config" || return 1
    cd "$runtime" || return 1
    unset DOTNET_RUNNING_IN_CONTAINER LSIO_FIRST_PARTY
    export DOTNET_EnableDiagnostics=0
    launch
}
