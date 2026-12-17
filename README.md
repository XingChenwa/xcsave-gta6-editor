# XC Save GTA VI Editor

**在 XC Save 里编辑 GTA VI 的 PS5 剧情存档。** 打开已解密的工作区，切换手动存档或自动存档，修改后在清单里一次核对多个槽位的变更。

[下载 Windows x64 安装包](https://github.com/XingChenwa/xcsave-gta6-editor/releases/latest) · [安装步骤](#安装与使用) · [功能与限制](module/README.md) · [开发与上游同步](docs/development.md)

![编辑器首页，包含存档槽切换、角色头像和分类入口](docs/home.png)

## 可以改什么

| 分类 | 常用功能 |
| --- | --- |
| 金钱与物品 | 修改现金和银行余额，补充随身物品 |
| 车库 | 查看车辆图片，修改车牌、车辆配置和车位 |
| 角色与衣橱 | 按图片挑选服装与发型，编辑搭配，预览 NPC 头像 |
| 剧情与世界 | 查看任务、奖杯和完成度，编辑支持的统计数据与位置 |
| 多槽保存 | 切换存档槽，撤销未保存的修改，写入后回读校验 |

<details>
<summary>查看衣橱与车库截图</summary>

![衣橱里的服装缩略图与颜色选项](docs/clothing.png)

![车库中的车辆大图预览](docs/car-preview.png)

</details>

本模块仅保留 Save Garage 第五步「修改」的编辑功能。主机连接、备份、解密、重新封装与传回由 XC Save 处理。部分选项取决于当前存档的进度和数据，任务等页面可供查阅。

## 安装与使用

需要 Windows x64 和 XC Save **0.1.0** 或更高版本。支持的 PS5 游戏编号为 `PPSA01547`、`PPSA38500` 和 `PPSA29660`。

1. 在 [Releases](https://github.com/XingChenwa/xcsave-gta6-editor/releases/latest) 的 **Assets** 下下载文件名以 `windows-amd64.zip` 结尾的安装包。包内自带 Python 运行时。GitHub 自动生成的 Source code 压缩包仅供开发。
2. 在 XC Save 里打开 **开发者接入 → 打开模块目录**，新建 `gta6-story-editor` 文件夹，将安装包解压进去。确认清单路径为 `gta6-story-editor/module.json`。
3. 进入 **模块商店 → 已安装** 刷新模块。从游戏库选择对应地区的 GTA VI 和备份，或在存档库打开已导入的 PS5 备份，选择 **GTA VI · 剧情存档编辑器**。
4. 选择存档槽，修改后核对底部清单，点击 **保存全部修改**。回到 XC Save 检查文件差异，再决定是否传回。

> **先保留原始备份。** 建议先用手动槽副本测试一项小改动。已用合成存档验证读写和桌面端接入，尚未完成 PS5 真机传回与游戏加载验证。实验性功能和底层数据修改可能损坏存档。

## 图片和隐私

基础图片随包提供。服装、发型、NPC、车辆、任务插图和卫星地图会按需从 savegarage.dev 加载，已查看的图片缓存在本机。图片请求包含公开图片路径或地图瓦片编号，不发送存档文件、账户信息或本地工作区路径。断网仍可编辑，在线 3D 模型未接入。

## 更新

**1.0.3** 适配 [XC Save 新版模块规范](https://betasave.xiaohaweb.com/docs/index.html)，补齐商店横幅、图标和游戏名称。模块按所选备份的清单读取存档，未选择备份时会提示选择。切换备份或升级前，请先保存并停止当前编辑器。

默认分支 `xc-save` 用于 XC Save 适配，`main` 保留上游代码。GitHub Actions 每 6 小时检查一次上游。发现新提交后尝试提取编辑器、构建并测试候选包。正式版本请以 [Releases](https://github.com/XingChenwa/xcsave-gta6-editor/releases) 为准。

## 来源与许可

Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)

本项目是 Save Garage 的非官方修改版，由 [XingChenwa](https://github.com/XingChenwa) 适配 XC Save。原作者 NotHGM 未制作、审核或支持此修改版。本项目与 Rockstar Games 或 Take-Two Interactive 无隶属关系。

代码适用 [GPL v3](LICENSE) 和 [NOTICE 附加条款](NOTICE)。游戏图片、字体及其他第三方资源的权利归各自权利人所有。详见[项目致谢](CREDITS.md)和[图片来源](module/ui/art/CREDITS.md)。
