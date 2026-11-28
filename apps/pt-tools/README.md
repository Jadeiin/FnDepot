# pt-tools

PT 站点自动化管理工具，以原生程序运行，不需要 Docker。安装后在飞牛桌面打开，或访问 `http://NAS-IP:8080/`。安装向导会要求设置管理员密码，用户名为 `admin`；登录后可在「系统 → 修改密码」中更改。忘记密码时，在飞牛应用设置里打开「重置管理员密码」，保存后重启应用。 [上游文档](https://firlab.app/pt-tools/) · [上游发布](https://github.com/sunerpy/pt-tools/releases)

## 数据目录

数据库 `torrents.db`、加密密钥 `secret.key`、暂存种子、日志和自动备份都保存在应用数据目录的 `data` 文件夹，包内通过 `~/.pt-tools` 指向该目录。`secret.key` 用于加密站点 Cookie、API Key 和通知通道凭证，**必须随数据库一起备份**；密钥丢失后这些凭证无法恢复。服务日志写入 `TRIM_PKGVAR/service.log`，应用自身的滚动日志在 `data/logs/`。 [数据与安全](https://firlab.app/pt-tools/reference/security)

升级会保留 `data` 目录。pt-tools 在启动时自动迁移数据库结构，并在迁移前生成备份；升级说明见[升级与备份](https://firlab.app/pt-tools/guide/upgrade)。

## 首次使用

1. 在「下载 → 下载器设置」中添加 NAS 上的 qBittorrent 或 Transmission，并检查连通性。下载器运行在 Docker 中时，填写 NAS 的局域网 IP 和映射到宿主机的端口。
2. 在「站点 → 站点列表」中添加站点认证。Cookie 站点可以用 [PT Tools Helper](https://github.com/sunerpy/pt-tools/tree/main/tools/browser-extension) 同步，API Key 与 Passkey 站点按[获取 Cookie 与 API Key](https://firlab.app/pt-tools/guide/get-cookie-apikey)填写。
3. 添加 RSS 订阅和过滤规则，在底部状态栏启动 RSS 任务，并按需打开「程序启动时自动运行」。没有关联过滤规则时只下载免费种子。
4. 需要整理媒体库时，先在飞牛应用设置中授权媒体目录，再在 pt-tools 中使用 NAS 上的绝对路径。

## 来源

[上游仓库](https://github.com/sunerpy/pt-tools) · [图标来源](https://github.com/sunerpy/pt-tools/tree/main/deploy/fnos/apps/pt-tools/fnos) · MIT License
