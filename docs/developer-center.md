# 飞牛开发者中心上架准备

本文记录 FnDepot 应用提交到[飞牛开发者中心](https://developer.fnnas.com/console/)所需的构建方式、发布材料和审核说明草稿。提交前请以开发者中心页面和[官方文档](https://developer.fnnas.com/docs/quick-started/publish-application/)为准。

## 1. 前置条件

- 已申请并激活开发者中心账号（提交实名信息，平台人工审核后通过邮件激活）。
- 已生成开发者私钥和 CSR，上传 CSR 后下载签名证书。签名材料只保存在开发机，不要放进仓库、GitHub Secrets 或 FPK 包：

```sh
mkdir -p ~/.fnos-signing && chmod 700 ~/.fnos-signing
cd ~/.fnos-signing
openssl req -new -newkey rsa:2048 -nodes \
  -keyout developer.key -out developer.csr \
  -subj "/CN=fnOS Development/O=fnOS/OU=P1"
chmod 600 developer.key

# 在开发者中心「开发者证书」上传 developer.csr，下载 developer.crt 后：
fnpack cert import -key ./developer.key -crt ./developer.crt
fnpack cert status
```

- 准备一台飞牛 fnOS 测试设备，并在计划支持的架构上完成真机验证。当前每个应用同时声明 `x86` 和 `arm`，两个架构都需要验证；未验证的架构不要随提交上传。

## 2. 构建签名包

`scripts/fpk.py` 会自动下载并校验 fnpack 1.3.4，支持 Linux x86_64、Linux aarch64 和 macOS arm64。其他环境可传 `--fnpack /path/to/fnpack`。

```sh
python3 -m unittest discover -s tests

python3 scripts/fpk.py build beszel-agent \
  --key ~/.fnos-signing/developer.key --cert ~/.fnos-signing/developer.crt
```

- 默认构建该应用声明的全部架构，产物在 `dist/<发布标签>/<arch>/`。
- 只提交签名包；`--nosign` 和 CI 产出的社区 FPK 仅供本地调试与 Moo 源分发，开发者中心不接受。
- 每个架构单独上传一个 FPK：`<package_id>_<version>_x86.fpk`、`<package_id>_<version>_arm.fpk`。
- 修改包内任何内容后重新运行 `fnpack build`，不要手工改动已签名 FPK 的内部文件。

## 3. 应用清单与提交字段

包名必须与 `manifest.appname` 一致，创建后不可修改。

| 应用目录 | 包名 `appname` | 显示名称 | 参考版本 | 端口 | 开发者（maintainer） | 发布者（distributor） |
| --- | --- | --- | --- | --- | --- | --- |
| `beszel-agent` | `beszel-agent` | Beszel Agent | `0.21.2-1` | 无 Web 端口 | henrygd | Jadeiin |
| `kavita` | `Kavita` | Kavita | `0.9.2000-1`（上游 `0.9.2`） | `5000` | Kavita | Jadeiin |
| `pt-tools` | `pt-tools` | pt-tools | `1.4.0` | `8080` | sunerpy | Jadeiin |
| `slskd` | `slskd` | slskd | `0.26.2-1` | `5030` | slskd | Jadeiin |
| `stump` | `stump` | Stump | `0.1.16` | `10801` | Stump | Jadeiin |

参考版本为 2026-12-17 的构建结果；实际版本由 `python3 scripts/fpk.py resolve <app>` 和构建产物确定。

- 开发者信息选择「显示开发者和发布者」时，开发者取 `maintainer`（上游项目），发布者取开发者账号名（Jadeiin）。
- 所有包均使用 `run-as=package`，以独立应用账号运行，不使用 root。
- 所有包均声明 `os_min_version=1.1.3100`、`source=thirdparty`、`disable_authorization_path=false`。`os_min_version` 是保守下限，应改成实际验证过的飞牛 fnOS 最低版本（在 `apps/<应用>/app.json` 中按应用调整）。
- 版本为 fnOS 原生三段式 `x.y.z`；需要同版本重发时使用 `x.y.z-r`（`revisions`），升级上游后自动回到无后缀版本号。
- Kavita 的四段上游版本按 `major.minor.(patch * 1000 + fourth)` 映射为三段，`0.9.1.4` 对应 `0.9.1004`。

## 4. 图标与截图

- 包内图标：`ICON.PNG`（64×64）与 `ICON_256.PNG`（256×256），均由各应用 `icon-64.png` / `icon-256.png` 生成。视觉主体统一为圆角矩形，透明圆角，主体留白清晰。
- 商店图标：使用各应用的 `icon-512.png`（512×512，sRGB PNG）。
- 截图要求：1920×1080，JPG 或 PNG，单张不超过 5 MB，最多 8 张，分桌面、手机、平板三组。只放真实界面，使用演示数据，不出现个人书库、站点 Cookie、Token 或私钥。
- 建议每个应用准备 3 张桌面截图：
  - Beszel Agent：安装向导、启用后的应用详情/状态、Beszel Hub 中该设备在线页面。
  - Kavita：首次创建管理员、书库首页、漫画/电子书阅读页。
  - pt-tools：安装密码向导、登录页、仪表盘/站点与任务页面。
  - slskd：登录页、搜索与下载列表、设置页。
  - Stump：首次设置、书库首页、阅读页。
- 已准备的商店截图：每个应用 3 张桌面 1920×1080 PNG，均为上游真实界面图（本地素材在 `~/.hermes/fndepot/store-screenshots/<应用>/`，来源与裁剪说明见 [screenshots/README.md](screenshots/README.md)）。

## 5. 审核说明草稿

审核说明最多 500 字，写给审核人员说明功能、权限、验证步骤与外部依赖。

### Beszel Agent

```text
开源 NAS 监控代理（https://github.com/henrygd/beszel）的原生重打包，无 Docker，独立包用户运行。无 Web 界面。默认仅使用 WebSocket 主动连接 Hub（关闭 SSH 监听）；若填写 SSH 端口，默认仅监听 IPv4（0.0.0.0，关闭 IPv6）；如确需 IPv6 直连，须在安装/配置向导中主动选择「IPv4 和 IPv6」并已明确提示公网暴露风险。验证：安装并填写向导→确认默认无公网 IPv6 监听→在 Hub 添加系统确认上线→启停→卸载。
```

### Kavita

```text
开源自托管漫画与电子书阅读服务器（https://github.com/Kareadita/Kavita）的原生重打包，无 Docker，独立包用户运行。首次启动已适配 v0.9.2 根目录 appsettings-init.json 模板并写入可写数据目录 config/appsettings.json，同时默认仅监听 IPv4 0.0.0.0:5000（关闭公网 IPv6），自带账号鉴权。验证：全新安装→打开 http://NAS-IP:5000→创建管理员→添加授权书库并阅读→启停→卸载（保留/删除数据）。
```

### pt-tools

```text
开源 PT 站点自动化工具（https://github.com/sunerpy/pt-tools）的原生重打包，无 Docker，使用独立包用户运行。安装向导设置管理员密码，用户名为 admin，登录后可在「系统 → 修改密码」修改。应用监听 8080 端口并自带账号鉴权；仅连接用户配置的 PT 站点、下载器与媒体服务器。数据库、secret.key、日志保存在应用数据目录 data，服务日志保存在应用数据目录。验证：安装并设置密码→登录→添加下载器→添加站点→停止/启动→卸载（保留/删除数据）。
```

### slskd

```text
带 Web 界面的开源 Soulseek 客户端（https://github.com/slskd/slskd）的原生重打包，无 Docker，独立包用户运行。已在启动环境中为 .NET 单文件程序配置可写的应用数据目录 DOTNET_BUNDLE_EXTRACT_BASE_DIR（TRIM_PKGVAR/.dotnet-bundle）、HOME 与 TMPDIR。Web 仅监听 IPv4 0.0.0.0:5030（关闭内置 HTTPS 与公网 IPv6）并使用向导账号鉴权；Soulseek P2P 默认 IPv4 50300。验证：安装并填写向导→启动并登录 Web→搜索与下载→启停→卸载。
```

### Stump

```text
支持 OPDS 的开源漫画与电子书阅读服务器（https://github.com/stumpapp/stump）的原生重打包，无 Docker，使用独立包用户运行。安装后打开 http://NAS-IP:10801 完成首次设置并创建管理员，再添加已授权目录中的书库。服务仅监听 10801 端口并自带账号鉴权；只读取用户授权的书库目录，不访问外部服务。配置、数据库与封面保存在应用数据目录 config。包内附带上游 PDFium 运行库。验证：安装→打开→创建管理员→添加书库→打开书籍→停止/启动→卸载（保留/删除数据）。
```

## 6. 提交与发布检查

- [ ] 开发者账号已激活，证书在有效期内，`fnpack cert status` 正常。
- [ ] 最终 FPK 使用当前开发者证书签名，不是 `--nosign` 或 CI 社区包。
- [ ] 在真实 fnOS 设备上验证安装、主要流程、停止/启动、覆盖升级、卸载（保留/删除数据）。
- [ ] `x86` 与 `arm` 分别在对应架构验证；未验证的架构不上传。
- [ ] 包名、显示名称、版本、描述、更新说明、`os_min_version` 与商店信息一致。
- [ ] 截图为真实界面（1920×1080，≤8 张，≤5 MB），不含个人数据或凭据。
- [ ] 开发者中心创建应用时包名与 `manifest.appname` 完全一致。
- [ ] 审核通过后在开发者中心执行「发布上线」，版本才正式上架。
