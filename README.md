# FnDepot

FnDepot 是飞牛 fnOS 原生 FPK 的打包与维护仓库。每个应用独立定义上游资产、目标架构和运行方式，共用版本跟踪、打包校验和发布流程。应用直接在 fnOS 上以专用包用户运行，无需 Docker。

## 当前应用

| 应用 | 应用 ID | 支持架构 | Web 端口 |
| --- | --- | --- | --- |
| [Beszel Agent](apps/beszel-agent/README.md) | `beszel-agent` | x86_64、ARM64 | — |
| [slskd](apps/slskd/README.md) | `slskd` | x86_64、ARM64 | `5030` |
| [Kavita](apps/kavita/README.md) | `Kavita` | x86_64、ARM64 | `5000` |
| [pt-tools](apps/pt-tools/README.md) | `pt-tools` | x86_64、ARM64 | `8080` |
| [Stump](apps/stump/README.md) | `stump` | x86_64、ARM64 | `10801` |
| [NUT Web GUI](apps/nut-webgui/README.md) | `nut-webgui` | x86_64、ARM64 | `9000` |

## 在 Moo 中订阅

在 Moo 的应用源设置中添加本仓库地址，或直接粘贴 [fnpack.json](https://raw.githubusercontent.com/Jadeiin/FnDepot/main/fnpack.json) 的 Raw 链接。

## 本地打包与开发者中心签名

需要 Python 3.9+。产物和 `SHA256SUMS` 默认保存到 `dist/<发布标签>/`。

```sh
# 列出应用
python3 scripts/fpk.py list

# 打包未签名社区 FPK（默认构建所有声明架构，可用 --tag / --arch 指定）
python3 scripts/fpk.py build stump

# 本地签名打包，用于提交飞牛开发者中心（自动下载并校验 fnpack 1.3.4；支持 Linux x86_64、Linux aarch64、macOS arm64）
python3 scripts/fpk.py build beszel-agent \
  --key /path/to/developer.key --cert /path/to/developer.crt
```

- **私钥只留在开发机**：不要将开发者私钥上传到 GitHub Secrets 或仓库。仅在本地使用 `--key` 和 `--cert` 签名、经真机测试后再到[飞牛开发者中心](https://developer.fnnas.com/console/)提审上架。 [官方签名流程](https://developer.fnnas.com/docs/quick-started/app-signing/) · [官方上架流程](https://developer.fnnas.com/docs/quick-started/publish-application/) · [上架准备与审核说明](docs/developer-center.md)
- 其他系统或离线环境可通过 `--fnpack` 和 `--asset-dir` 指定本地文件，构建仍校验所有资产的大小与 SHA-256。
- 各应用的 `icon-512.png` 用于开发者中心商店图标；包内使用 `icon-64.png` 与 `icon-256.png`，均为透明圆角矩形风格。

## 自动跟版（GitHub Actions）

[工作流](.github/workflows/fpk.yml)每 6 小时检查一次各应用上游最新稳定 Release，推送到 `main` 时也会跑一次校验构建：

- **社区源自动发布**：将仓库 Actions 变量 `FNPACK_PUBLISH` 设为 `true`，定时任务会自动构建无签名社区 FPK、发布 GitHub Release 并同步更新 [fnpack.json](fnpack.json)。手动触发时勾选 `publish` 即可发布。
- **版本规则**：包内版本采用 fnOS 原生 `x.y.z`（四段上游如 Kavita 按 `major.minor.(patch * 1000 + fourth)` 映射为三段）。若需在同一上游版本上发布打包修复，在对应 `app.json` 中添加按版本绑定的 `"revisions": {"0.1.16": 1}`，生成 `0.1.16-1`；下次上游升级时自动回到无后缀版本号。

## 添加应用

1. 在 `apps/<名称>/` 新建 `app.json`，填写上游仓库、`package_id`、应用信息、可执行文件名和各架构资产文件名（支持 `{tag}` / `{version}`）。Web 应用填写 `port`，四段版本填 `"version_parts": 4`，附带运行库时填 `runtime_assets`，`categories` 填一到两个 FnDepot V2 固定分类。参考 [slskd](apps/slskd/app.json) 与 [Stump](apps/stump/app.json)。
2. 放入 `service.sh`、`icon-64.png`、`icon-256.png`、`icon-512.png`，按需添加 `README.md`、`LICENSE`、`wizard/` 或 `cmd/`。共享生命周期脚本见 [packaging/main](packaging/main)，日志写入 `TRIM_PKGVAR/service.log`。
3. 卸载默认保留 `TRIM_PKGVAR` 数据，选择「删除应用数据」时由 [uninstall_callback](packaging/uninstall_callback) 清理。

## 来源

打包保留上游归档中的许可文件，并在 `UPSTREAM.txt` 记录源码、资产下载地址和 SHA-256。
