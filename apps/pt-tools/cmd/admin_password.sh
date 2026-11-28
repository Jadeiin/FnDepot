# Reject the edge whitespace that upstream strings.TrimSpace would remove.
# Match the non-ASCII Unicode White_Space characters as UTF-8 bytes.
validate_admin_password() {
    password="${wizard_admin_password:-}"
    confirm="${wizard_admin_password_confirm:-}"
    label="$1"

    case "$password" in
        ''|*'
'*) fail "请填写${label}，且不能包含换行。" ;;
    esac
    if ! printf '%s\n' "$password" | LC_ALL=C awk '
        BEGIN {
            space = "[[:space:]]|\302[\205\240]|\341\232\200"
            space = space "|\342\200[\200-\212\250\251\257]|\342\201\237|\343\200\200"
        }
        $0 ~ "^(" space ")|(" space ")$" { exit 1 }
    '; then
        fail "${label}首尾不能包含空白字符。"
    fi

    # Count UTF-8 characters independently of the shell locale.
    [ "$(printf %s "$password" | LC_ALL=C tr -d '\200-\277' | wc -c)" -ge 8 ] ||
        fail "${label}至少需要 8 个字符。"
    [ "$(printf %s "$password" | wc -c)" -le 256 ] ||
        fail "${label}不能超过 256 字节。"
    [ "$password" = "$confirm" ] || fail "两次输入的${label}不一致。"
}
