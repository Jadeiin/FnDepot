# 商店截图素材

每个应用 3 张桌面截图，1920×1080 PNG，单张 ≤ 5 MB，用于飞牛开发者中心「商店截图（桌面）」。

处理方式：取上游公开的真实界面图，裁掉浏览器栏/设备 mockup，等比缩放后用边缘像素延展补齐到 1920×1080（不拉伸 UI）。

本地成品路径：`~/.hermes/fndepot/store-screenshots/<应用>/`（不入库，避免仓库体积膨胀）。

| 应用 | 文件 | 上游来源 |
| --- | --- | --- |
| Beszel Agent | `01-dashboard.png` | https://beszel.dev/image/dashboard.png |
|  | `02-system.png` | https://beszel.dev/image/system-full.png（截取顶部 1422×900） |
|  | `03-notifications.png` | https://beszel.dev/image/settings-notifications.png |
| Kavita | `01-library-series.png` | https://www.kavitareader.com/img/hero/homepage-dark10.png |
|  | `02-library-series-2.png` | https://www.kavitareader.com/img/hero/homepage-dark6.png |
|  | `03-library-series-3.png` | https://www.kavitareader.com/img/hero/homepage-dark3.png |
| slskd | `01-dashboard.png` | https://github.com/user-attachments/assets/4cec1b1e-7a38-4c09-a906-ef60ea41d65d（0.26.0 Release） |
|  | `02-search.png` | https://user-images.githubusercontent.com/17145758/193286989-30bd524d-81b6-4721-bd72-e4438c2b7b69.png |
|  | `03-downloads.png` | https://user-images.githubusercontent.com/17145758/193288396-dc3cc83d-6d93-414a-93f6-cea0696ac245.png |
| Stump | `01-library.png` | https://github.com/user-attachments/assets/6557630c-9c06-484e-bba7-645a156e735b（PR #1233，裁掉顶部 330 px 浏览器栏） |
|  | `02-series.png` | https://github.com/user-attachments/assets/5da4e73d-c552-42f2-ada3-a710f53548e8（PR #1233，裁掉顶部 330 px 浏览器栏） |
|  | `03-overview.png` | https://github.com/user-attachments/assets/2a050945-6601-4e42-abb8-23e4b72173ff（PR #1233，裁掉顶部 330 px 浏览器栏） |

开发者中心上传位置：应用 → 新版本 → 商店截图 → 桌面。当前 4 个应用已带这 3 张截图提交审核（2026-12-18）。审核期间截图只读；若需修改，可在审核通过后的待发布阶段使用「变更商店截图」，或撤销审核后修改再重新提交。
