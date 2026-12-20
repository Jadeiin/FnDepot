# AGENTS.md

FnDepot 是飞牛 fnOS 原生 FPK（无 Docker，专用包用户运行）打包仓库，同时服务两个渠道：
- **GitHub Releases + Moo 社区源（`fnpack.json`）**：由 GitHub Actions 自动构建发布无签名社区 FPK。
- **飞牛开发者中心（官方应用中心）**：在开发机本地用开发者证书签名并经真机验证后网页提交审核。

## 目录结构

- `apps/<slug>/`：单应用配置与资源（`app.json`、`service.sh`、`icon-{64,256,512}.png`，按需包含 `cmd/`、`wizard/`、`LICENSE`、`README.md`）。
- `packaging/`：共享生命周期脚本（`main`、`uninstall_callback`）与默认卸载向导（`wizard/uninstall`）。
- `scripts/fpk.py`：上游解析、纯 Python 社区打包与调用 `fnpack 1.3.4` 的本地签名构建。
- `scripts/fnpack_index.py`：从正式 GitHub Releases 生成 FnDepot V2 / Moo 索引 `fnpack.json`。
- `.github/workflows/fpk.yml`：定时跟版、校验、发布社区 Release 与同步 `fnpack.json`。
- `docs/developer-center.md`：飞牛开发者中心提审字段与审核说明草稿。
- `tests/`：打包、索引、生命周期脚本和向导回调的单元测试。

## 架构与发布约束

1. **签名分工（硬约束）**
   - **CI 只出无签名社区包**：`.github/workflows/fpk.yml` 每 6 小时自动检查上游（仓库变量 `FNPACK_PUBLISH=true`），绝不向 GitHub Secrets 上传开发者私钥或启用云端自动签名（飞牛协议要求私钥仅存本地、单账号仅一张有效证书；自动签名未审计上游有供应链责任风险，证书过期/注销还会破坏历史社区包安装）。
   - **官方上架仅本地签名**：在开发机执行 `python3 scripts/fpk.py build <app> --key <key> --cert <cert>`。私钥与证书存放在仓库外受保护目录（如 `~/.local/share/fnos-signing/`，私钥权限 `600`），严禁进入仓库、CI 或 `.fpk` 内部。
   - **社区包与签名包分开验证**：修改任何包内文件后必须重新打包签名，禁止手工修改已签名的 `.fpk`。

2. **版本规范（硬约束）**
   - 统一采用 fnOS / `fnpack 1.3.4` / Moo 原生三段式 **`x.y.z`**，同版本修包使用 **`x.y.z-<rev>`**（`<rev>` 为正整数）。
   - **禁止**把 patch 乘 100 拼修订号（如 `0.1.1601`），也**禁止**使用黏滞全局 `package_revision`。修包须在 `apps/<slug>/app.json` 中使用按上游版本绑定的 `"revisions": {"0.26.2": 1}`，上游升版时自动回到无后缀版本。
   - 仅四段上游版本（如 Kavita `0.9.1.4`）因 `fnpack` 强制三段，设置 `"version_parts": 4` 按 `major.minor.(patch * 1000 + fourth)` 映射（如 `0.9.1004`），修包仍追加 `-<rev>`（`0.9.1004-1`）。
   - 已发布的正式 GitHub Release tag 不覆盖；需重发同上游版本时递增 `revisions`。

3. **未经用户明确许可禁止打上游补丁（硬约束）**
   - 禁止自作主张修改上游源码、重新编译替换上游二进制、添加 `payload-overlay` / 补丁文件，或以上游默认行为不符合要求为由做任何本地 patch。
   - 发现上游行为不符合审核要求或需要偏离上游时，先停下并如实报告差异、风险与可选方案，等用户明确同意后再动手；不得先斩后奏。

## 飞牛应用中心审核红线（历次驳回与平台规则凝练）

所有准备提交开发者中心的应用（及通用打包逻辑）必须逐项满足以下要求：

1. **默认关闭公网 IPv6 监听与未声明端口**
   - 常见陷阱：Go `net.Listen("tcp", ":port")`、.NET Kestrel `ListenAnyIP` / `IPAddress.IPv6Any` 在 Linux 上会绑定 `[::]:port` 暴露公网 IPv6；部分程序还会默认额外开启未声明的 HTTPS 端口（如 slskd 默认 `[::]:5031`）。
   - 要求：服务默认强制仅绑定 IPv4（如 `0.0.0.0:<port>`、`tcp4`、`--http-ip-address 0.0.0.0`），关闭未在 `manifest.service_port` 声明的端口（有固定端口时保持 `checkport=true`）。
   - 若确有业务需要监听 IPv6，必须**默认关闭**，在安装/配置向导中提供用户主动开关（推荐 `radio` 明确值），并清晰提示公网暴露风险与防火墙建议。

2. **严格限制文件访问与目录浏览边界**
   - 审核要求：应用内置目录选择器、书库/媒体库路径及文件读写接口**不得列出或访问 `/etc`、`/proc`、`/root` 等系统目录**，必须限制在用户授权目录（`TRIM_DATA_ACCESSIBLE_PATHS`、`/var/apps/<app>/share/`、已授权 `/vol*` 路径）及应用自身数据目录（`TRIM_PKGVAR`）。
   - 路径校验须先规范化再按完整目录边界判断，防范 `../` 路径穿越、编码绕过、前缀伪装（如 `/vol1/share-other`）与符号链接逃逸。
   - 打包前评估：对于带 Web 目录浏览器的上游程序（如 Kavita、Stump 等），务必验证目录选择器是否能限制到授权目录；若上游二进制直接放开宿主机根目录浏览，先停下向用户报告，经用户明确许可后才可通过上游配置、隔离/代理限制或源码补丁处理，否则会被审核驳回（见上方“未经用户明确许可禁止打上游补丁”）。

3. **适配 fnOS 受限运行环境（无 `$HOME`、精简 `PATH`、专用包用户）**
   - fnOS 以专用包用户（`run-as=package`）执行生命周期脚本，且不保证存在 `HOME`、完整 `PATH`、`LANG`、`TZ`。
   - `.NET` 单文件自解压程序必须创建并导出位于 `$TRIM_PKGVAR` 下的 `0700` 可写目录：`DOTNET_BUNDLE_EXTRACT_BASE_DIR`、`HOME`、`TMPDIR`（并设 `DOTNET_EnableDiagnostics=0`），否则 apphost 会在进入 `Main` 前退出（App Center 报错 `10330`）。
   - 依赖系统命令（如 `uname`、`sed`、`cp`）的脚本须在入口尽早补齐 `PATH="${PATH:+$PATH:}/usr/bin:/bin"`；注意清理可能干扰原生运行的容器变量（如 `unset DOTNET_RUNNING_IN_CONTAINER LSIO_FIRST_PARTY`）。
   - `install_callback` / `config_callback` 写入 `$TRIM_PKGETC` 凭据时使用 `umask 077` 临时文件原子替换，并加保护性 `chown "${TRIM_UID}:${TRIM_GID}" "$TRIM_PKGETC" "$tmp" 2>/dev/null || true`。
   - 启动或回调失败时，向 `$TRIM_TEMP_LOGFILE` 写入明确中文错误信息后再以非零退出。

4. **核对上游归档布局与首次启动初始化**
   - 上游发版可能改变归档内文件路径（如 Kavita v0.9.2 将 `config/appsettings-init.json` 移至归档根目录）。升级或首次适配时必须核对实际解压路径与首次启动初始化流程。
   - 应用需写回的配置文件（如 JWT 密钥、配置 JSON）必须在 `$TRIM_PKGVAR` 中生成**普通可写文件**，禁止软链到只读 `$TRIM_APPDEST/payload` 或依赖程序跨目录移动只读软链。

5. **权限、鉴权、卸载与商店材料**
   - 坚持 `run-as=package`，禁止以 `root` 长期运行监听服务；独立端口 Web 服务须自带账号鉴权。
   - 卸载默认保留数据；选择删除数据时由 `packaging/uninstall_callback` 校验 `$TRIM_PKGVAR` 实际路径为 `*/@appdata/$TRIM_APPNAME`，并使用 `find -P . -xdev -mindepth 1 -delete` 避免跟随软链误删用户共享文件。
   - `app.json` 维护 `distributor`、`distributor_url`、`os_min_version`（按实测下限填写）；商店图标用 `icon-512.png`，包内用 `icon-64.png` / `icon-256.png`；带 Web 界面的应用提审须附真实界面截图（1920×1080 PNG/JPG，≤ 5 MB），审核说明写清端口/IP 策略、权限边界与复核步骤。

## 开发风格与验证

- **保持简洁克制**：代码与 Shell 脚本直白、必要即可，避免过度防御性样板和脱离实际需求的复杂校验。
- **不留临时垃圾**：不要在仓库、`dist/` 或 `/tmp` 留下抓包页面、废弃 CSR、临时下载包或测试草稿；`*.key`、`*.crt`、`*.csr` 严禁入库。
- **工具链与提交前检查**：仓库通过 `mise.toml` 统一管理工具链（`python 3.11`、`prek`、`shellcheck`、`actionlint`），并通过 `.pre-commit-config.yaml` + `prek` 执行提交前校验（密钥/证书防误提交、空白字符、JSON/YAML/TOML、向导 JSON、`shellcheck`、`actionlint` 与全量单测）。首次克隆后执行：

```sh
mise trust && mise install
mise exec -- prek install
```

- 手动全量检查：

```sh
mise exec -- prek run --all-files
```

- 修改监听行为、初始化逻辑或打包规则时，补充对应单元测试（`tests/test_fpk.py` / `tests/test_fnpack_index.py`）；有条件时用真实二进制核对 `ss -lntup` 监听地址，最终签名包须在目标架构 fnOS 设备上实测全新安装、核心流程、启停、升级和卸载。
