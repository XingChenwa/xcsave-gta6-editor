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

本模块仅保留 Save Garage 第五步「修改」的编辑功能。XC Save 负责主机连接、PS5 镜像解密、备份与传回。编辑器按各槽原有的 JSAV 或 ASAV 格式保存剧情文件。部分选项取决于当前存档的进度和数据，任务等页面可供查阅。

## 安装与使用

需要 Windows x64，推荐 XC Save **0.1.5 或更高版本**，以便选择解密范围。模块仍接受 0.1.0 起的完整工作区。支持的 PS5 游戏编号为 `PPSA01547`、`PPSA38500` 和 `PPSA29660`。

1. 在 [Releases](https://github.com/XingChenwa/xcsave-gta6-editor/releases/latest) 的 **Assets** 下下载文件名以 `windows-amd64.zip` 结尾的安装包。包内自带 Python 运行时。GitHub 自动生成的 Source code 压缩包仅供开发。
2. 升级前先保存并停止编辑器。将 ZIP 拖入 **模块管理**，核对版本、权限和文件摘要后安装。如果客户端没有本地安装入口，可通过 **开发者接入 → 打开模块目录** 手动解压到 `gta6-story-editor` 文件夹，确认清单路径为 `gta6-story-editor/module.json`。
3. 从游戏库选择对应地区的 GTA VI 和备份，或在存档库打开已导入的 PS5 备份，选择 **GTA VI · 剧情存档编辑器**。
4. 选择存档槽，修改后核对底部清单，点击 **保存全部修改**。回到 XC Save 检查文件差异，再决定是否传回。

> **先保留原始备份。** 建议先用手动槽副本测试一项小改动。已用合成存档验证读写和桌面端接入，尚未完成 PS5 真机传回与游戏加载验证。实验性功能和底层数据修改可能损坏存档。

## PS5 解密范围

| 在 XC Save 中选择 | 编辑器会打开什么 |
| --- | --- |
| 单个存档槽 | 所选镜像中的剧情进度。原列表第 16 个镜像也可从 `image-000` 载入。 |
| 单个游戏 | 这款游戏的可编辑进度。异常镜像会单独提示，其他镜像可继续编辑。 |
| 全部解密 | 仅处理上述 GTA VI 游戏编号。保存只修改清单中确认的目标文件。 |

“已关联存档”表示工作区已连接。每个 GTA VI 镜像都需要自己的 `sce_sys/param.sfo`。如果提示文件缺失、损坏或游戏编号不一致，请在 XC Save 重新导入对应备份，切勿从其他镜像补文件。0.1.5 没有提供范围标记时，模块仍按清单逐项识别。

### 同一个槽位为什么有两种格式

[XC Save 文档中的样本](https://betasave.xiaohaweb.com/docs/index.html#ps5-formats)显示，同一份自动存档经 GarlicSaves 处理后是 JSAV，经 MoonStudio 处理后仍是 ASAV。两者都叫 `memory.dat`。解密范围只决定包含哪些镜像。编辑器会检查每个文件的实际格式，缺少 `chives.dat` 也可以打开，无需自行补文件或重复解密。

如果页面提示「仅本地」，保存只会更新本地工作区。需要传回时，请在 XC Save 选中原来的 PS5 备份，使用「导入替换」，预览差异后再确认。

## 图片和隐私

基础图片随包提供。服装、发型、NPC、车辆、任务插图和卫星地图会按需从 savegarage.dev 加载，已查看的图片缓存在本机。图片请求包含公开图片路径或地图瓦片编号，不发送存档文件、账户信息或本地工作区路径。断网仍可编辑，在线 3D 模型未接入。

如需关闭在线图片，在 **模块管理 → 独立设置与开发调试** 保存 `{"onlineImages":false}` 并重启模块。内置图片和已缓存的图片仍可使用。恢复默认设置可填 `{}`。

## 更新

**1.0.7** 合入 1.0.6-beta.1 的存档修复，保留 1.0.5 的编辑功能。

- 同一工作区可以混合打开 JSAV 和 ASAV，槽位列表显示各自的格式。多个 ASAV 首次加载可能需要一些时间。
- ASAV 按本槽模板写回，自动槽保留 2 MiB，带零填充的手动槽保留原容量。伴随文件保持不变。
- 保存前逐一回读临时文件并核对剧情数据，全部通过后才替换。替换后再次核对文件，写入异常时尝试回滚。

**1.0.5** 已合入 [Save Garage 1.64.0](https://github.com/NotHGM/save-garage/tree/81bd97797038f153862b645191b6e7fe57ac8841) 的编辑器改动。

- 身体滑块可单独重置为默认值，保留其他外观设置。实验性修改请先备份。
- 在衣柜中首次添加发型、妆容或纹身时，按角色和类别提示游戏内美发沙龙可能失效的风险。取消后不添加该项。
- 车库会拦截已知会导致游戏崩溃的消防车和轮椅加速改装，仍允许移除已有的改装。

**1.0.4** 适配 [PS5 三种解密范围](https://betasave.xiaohaweb.com/docs/index.html#ps5-scope)。打开和写入前核对同槽元数据，编辑期间文件变化会阻止覆盖。新增模块权限说明和在线图片开关。

**1.0.3** 适配 [XC Save 新版模块规范](https://betasave.xiaohaweb.com/docs/index.html)，补齐商店横幅、图标和游戏名称。模块按所选备份的清单读取存档，未选择备份时会提示选择。切换备份或升级前，请先保存并停止当前编辑器。

默认分支 `xc-save` 用于 XC Save 适配，`main` 保留上游代码。GitHub Actions 每 6 小时检查一次上游。发现新提交后尝试提取编辑器、构建并测试候选包。正式版本请以 [Releases](https://github.com/XingChenwa/xcsave-gta6-editor/releases) 为准。

## 来源与许可

Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)

本项目是 Save Garage 的非官方修改版，由 [XingChenwa](https://github.com/XingChenwa) 适配 XC Save。原作者 NotHGM 未制作、审核或支持此修改版。本项目与 Rockstar Games 或 Take-Two Interactive 无隶属关系。

代码适用 [GPL v3](LICENSE) 和 [NOTICE 附加条款](NOTICE)。游戏图片、字体及其他第三方资源的权利归各自权利人所有。详见[项目致谢](CREDITS.md)和[图片来源](module/ui/art/CREDITS.md)。
