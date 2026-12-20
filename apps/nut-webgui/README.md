# NUT Web GUI

轻量级 Network UPS Tools（NUT）Web 监控界面，可查看 UPS 状态、电量、负载与各项指标，并可按权限执行受控命令。原生运行，无需 Docker。 [上游发布](https://github.com/SuperioOne/nut_webgui/releases) · [上游文档](https://nwg.smdd.dev/) · [图标来源](https://github.com/SuperioOne/nut_webgui/blob/v0.11.0/dist/icon.svg)

安装时填写 NUT 服务器地址和端口（默认 `127.0.0.1:3493`，也可以填局域网内其他 NUT 服务器）以及 Web 管理员账号。Web 界面仅监听 IPv4 地址 `0.0.0.0` 的 `9000` 端口（访问 `http://NAS-IP:9000/`），默认启用账号鉴权。未填写 NUT 用户名和密码时为只读模式；填写后允许在界面执行 `setvar`、`instcmd` 和 `fsd` 调用，实际权限取决于 NUT 账号本身。

安装向导把 NUT 连接信息保存在 `TRIM_PKGETC/credentials`，把 Web 账号保存在 `TRIM_PKGETC/users.toml`；会话签名密钥保存在 `TRIM_PKGVAR/server.key`。修改 NUT 或管理员设置后，重启应用即可生效。 [上游配置](https://github.com/SuperioOne/nut_webgui/blob/master/docs/src/03_configuration.md) · [上游认证](https://github.com/SuperioOne/nut_webgui/blob/master/docs/src/05_authentication.md)
