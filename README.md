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

## 本地打包

用 Python 3.9+。构建脚本会固定并校验 `fnpack` 1.3.4，在 Linux x86_64 和 macOS ARM64 上自动下载。其他构建主机可通过 `--fnpack /path/to/fnpack` 提供对应版本。产物和校验清单默认保存到 `dist/<发布标签>/`。 [fnpack 官方文档](https://developer.fnnas.com/docs/cli/fnpack/)

```sh
python3 scripts/fpk.py list
app=slskd
plan=$(mktemp)
python3 scripts/fpk.py resolve "$app" > "$plan" && python3 scripts/fpk.py build "$plan"
rm -f "$plan"
```

`resolve` 默认取 GitHub 的最新稳定 Release。用 `--tag` 可指定完整的上游 Tag。`build` 默认构建应用声明的所有架构，也可用 `--arch x86` 或 `--arch arm` 选择其中一个。`resolve --metadata` 和 `build --asset-dir` 可以复用已下载的 Release JSON 和产物，构建仍校验每个资产的大小和 SHA-256。

## 自动跟版

工作流从 `apps/*/app.json` 生成构建矩阵，每天检查已登记的上游。相关变更推送到 `main` 时也会触发。手动运行时可以输入应用目录名，默认 `all`。指定上游 Tag 时需要选择单个应用。默认以调试模式打包，将 FPK 和 `SHA256SUMS` 上传为保留 14 天的 Actions Artifact。定时任务会复用同一提交、同一上游资产的有效 Artifact。 [GitHub Actions 工作流](.github/workflows/fpk.yml)

手动发布时启用 `publish`，并选择 `signing`。GitHub Release 标签为 `<应用目录名>-v<上游版本>`，有打包修订时追加 `-r<修订号>`。已有正式 Release 会跳过，草稿可以在重跑时补齐。

- `unsigned` 发布未签名的社区 FPK，适用于支持安装社区 FPK 的 fnOS 系统。将仓库 Actions 变量 `FNPACK_PUBLISH` 设为 `unsigned` 可启用定时跟版发布。
- `signed` 读取仓库已有的 Actions Secrets `FNPACK_SIGNING_KEY` 和 `FNPACK_SIGNING_CERT`。将 Actions 变量 `FNPACK_PUBLISH` 设为 `signed` 或 `true` 可启用定时签名发布。申请飞牛开发者证书后可按下文在本地签名。

## 提交飞牛应用中心

飞牛于 2026 年 11 月 19 日在 `fnpack` 1.3.3 加入 FPK 签名支持，12 月 3 日更新到 1.3.4。应用首次上架和更新均需使用提交账号的有效证书签名，经开发者中心解析、审核后再点击「发布上线」。飞牛公开的开发文档提供网页提交入口，开放 API 面向 NAS 应用运行能力。 [开放平台更新日志](https://developer.fnnas.com/docs/update-log/) · [官方上架流程](https://developer.fnnas.com/docs/quick-started/publish-application/) · [开放 API 概览](https://developer.fnnas.com/api/overview/)

1. 申请并激活飞牛开发者账号，在开发机上生成私钥和 CSR。向飞牛上传 CSR 并下载签发的证书。将私钥和配套证书存放在开发机上仓库之外的受保护目录。 [官方签名流程](https://developer.fnnas.com/docs/quick-started/app-signing/) · [应用上架协议](https://developer.fnnas.com/app-publishing/)
2. 在 `Native fnOS FPKs` 工作流手动选择应用，勾选 `developer_center`，保留 `publish=false`。下载 `fnos-developer-center-plan-*` Artifact，解压得到 `upstream.json` 和 `SOURCE_COMMIT`。同标签已有 GitHub Release 时也可生成构建计划。
3. 在开发机上使用 `SOURCE_COMMIT` 对应的 FnDepot 代码，运行下面的命令并替换文件路径。`dist/fnos-developer-center/<发布标签>/` 会包含各架构的签名 FPK、`SHA256SUMS`、图标和上架说明。

   ```sh
   python3 scripts/fpk.py build /path/to/upstream.json --developer-center \
     --key /path/to/developer.key --cert /path/to/developer.crt
   ```

4. 在产物目录运行 `sha256sum -c SHA256SUMS`，在目标架构及系统版本上验证签名包的安装、升级和卸载。从已有社区包迁移时，用更高包内版本的签名包测试保留数据的覆盖升级。同一上游版本可按下文递增 `package_revision`。
5. 在开发者中心创建应用或为已有应用新增版本。核对应用 ID、上游项目及素材的分发授权和已验证的系统范围。上传对应架构的 FPK、图标和真实截图，填写审核说明。飞牛审核通过后，在开发者中心点击「发布上线」。 [飞牛开发者中心](https://developer.fnnas.com/console/)

## 在 Moo 中订阅

1. 在 Moo 的应用源设置中添加这个 GitHub 仓库地址，或直接粘贴默认分支下 `fnpack.json` 的 Raw 链接。 [Jadeiin 应用源](https://raw.githubusercontent.com/Jadeiin/FnDepot/main/fnpack.json) · [Moo 应用源协议](https://github.com/Blue-Mink/moo/blob/v0.6.566/docs/Moo%E5%BA%94%E7%94%A8%E6%BA%90%E5%8D%8F%E8%AE%AE.md)
2. 源同步后即可选择安装。Moo 通过 FPK 的应用 ID 和包内版本匹配可用更新。Kavita 的应用 ID 为 `Kavita`，上游 `v0.9.1.4` 的打包修订 `r2` 对应包内版本 `0.9.100402`。

发布完成后，工作流用正式 Release 中各架构 FPK 的下载地址、SHA-256 和字节大小更新默认分支上的 [fnpack.json](fnpack.json)。首次发布前索引为空。重跑发布也会同步已有 Release。

## 添加应用

1. 在 `apps/<名称>/` 新建 `app.json`，填写 GitHub 上游仓库、稳定且唯一的 `package_id`、应用信息和 Linux 可执行文件名。有 Web 界面的应用用 `port` 指定桌面入口端口。`assets` 按 `x86` 或 `arm` 声明可用的 ZIP 或 TAR.GZ 文件名，可用 `{tag}` 引用完整 Tag，用 `{version}` 引用去掉 `v` 前缀的版本。四段版本的上游设 `version_parts` 为 `4`，包内版本按 `major.minor.(patch * 1000 + revision)` 转成三段。`categories` 可选，填写一到两个 FnDepot V2 固定值，第一项为主分类，默认是 `["系统工具"]`。 [应用配置示例](apps/slskd/app.json) · [FnDepot V2 分类](https://github.com/EWEDLCM/FnDepot/blob/main/README.md#42-固定分类)
2. 放入 `service.sh`、`icon-64.png`、`icon-256.png`。`service.sh` 设置 `binary` 并定义 `start_service`，用共享的 `launch` 启动原生程序。`package_user` 可指定运行用户和组，省略时用包 ID 将连字符替换为下划线。需要向导或自定义生命周期回调时，按 fnOS 文件名放到应用目录的 `wizard/` 或 `cmd/`。 [运行适配示例](apps/slskd/service.sh) · [共享生命周期脚本](packaging/main)
3. 用 `python3 scripts/fpk.py list` 确认应用已发现，按本地打包流程生成 FPK，再到测试设备验证安装和升级。可添加 `README.md` 作为 Moo 应用详情页的安装说明。

应用可以通过 `runtime_assets` 为每个架构附带一个运行库归档。每条记录填写 `name`、`url`、`size` 和 `sha256`，归档校验后解压到 `payload/runtime`。用 `--asset-dir` 构建时也须放入这些归档。若上游归档缺少应用许可，可在应用目录添加 `LICENSE` 随包提供。 [Stump 配置示例](apps/stump/app.json)

索引的 `categories` 使用 FnDepot V2 的分类值，`labels` 按相同顺序使用 Moo 的分类键。例如 `系统工具` 对应 `devtools`（开发工具）。 [Moo 分类清单](https://github.com/Blue-Mink/moo/blob/v0.6.566/docs/Moo%E5%BA%94%E7%94%A8%E6%BA%90%E5%8D%8F%E8%AE%AE.md#L217-L239)

`package_revision` 默认是 `0`。在同一上游版本上发布打包修复时，将其设为 `1` 到 `99` 之间的递增值。包内版本的末段会乘以 `100` 再加上修订号。启用后，跟进新上游版本时继续使用非零修订号，保持包版本递增。

## 安装验证

在测试设备上用飞牛应用中心手动安装与设备匹配的架构。默认产物是 `fnpack --nosign` 生成的本地调试包。 [飞牛测试应用文档](https://developer.fnnas.com/docs/quick-started/test-application/)

共享启动脚本将日志写到各应用的 `TRIM_PKGVAR/service.log`。测试时检查启停和覆盖升级后数据是否保留。应用专属配置见收录列表中的安装说明。

## 卸载

在飞牛应用中心卸载时，各应用都默认选择「保留数据」，便于重装时继续使用。选择「删除应用数据」会清空该应用的 `TRIM_PKGVAR`，包括 slskd 保存在其中的下载文件。应用中心负责管理目录本身。 [飞牛卸载向导文档](https://developer.fnnas.com/docs/core-concepts/wizard/) · [飞牛生命周期文档](https://developer.fnnas.com/docs/core-concepts/framework/)

Moo 0.6.566 的一键卸载使用保留数据模式。 [Moo 卸载实现](https://github.com/Blue-Mink/moo/blob/v0.6.566/internal/api/store_ops.go#L387-L393)

## 来源

打包保留上游归档中的许可文件，并在 `UPSTREAM.txt` 记录源码、二进制资产和 SHA-256。图标来源见各应用说明。
