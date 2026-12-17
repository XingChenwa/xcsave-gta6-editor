# GTA VI · 剧情存档编辑器 1.0.7

1.0.7 保留 1.0.5 的修改功能，合入 1.0.6-beta.1 的存档修复。按[每个剧情文件的实际格式](https://betasave.xiaohaweb.com/docs/index.html#ps5-formats)读取和保存，支持同一工作区混合使用 JSAV 和 ASAV。多槽首次加载时请等待校验完成。ASAV 使用本槽模板重新封装，自动槽保持 2 MiB，带零填充的手动槽保留原容量。缺少 chives.dat 也可以打开，无需重复解密。

1.0.5 合入 Save Garage 1.64.0 的编辑器更新。新增身体滑块重置、衣柜美发沙龙风险确认和部分车辆的改装保护。保留 XC Save 三种解密范围、同槽校验、离线图片设置和多槽保存。

1.0.4 适配 [PS5 单槽、单游戏和全部解密](https://betasave.xiaohaweb.com/docs/index.html#ps5-scope)。不依赖原槽位顺序，也不按镜像数量猜测范围。全部解密时仅识别受支持的 GTA VI 游戏编号。每个镜像须有自己的 sce_sys/param.sfo。缺失、无效或游戏编号不一致时会跳过该镜像，请通过 XC Save 重新导入该备份，切勿从其他槽位补文件。保存前会再次核对清单、同槽元数据和存档。

可在「模块管理 → 独立设置与开发调试」保存 `{"onlineImages":false}` 并重启模块以关闭在线图片，内置和缓存图片仍可使用。填入 `{}` 恢复默认设置。

1.0.3 支持新版 XC Save 模块商店，提供封面、详情横幅、工具图标和三个地区版本的游戏名称。模块需要关联 PS5 备份，提供编辑、解析和写入校验。游戏编号匹配忽略大小写。

1.0.2 恢复角色立绘、头像、车辆、车牌及物品插图，保留总览的四张离线 NPC 头像。图片来源和署名见 [原项目图片说明](ui/art/CREDITS.md)。游戏图像版权归原权利人所有，不包含在代码的 GPL 许可内。

浏览对应内容时，模块会按需向 savegarage.dev 请求公开的 [服装和 NPC 头像](https://savegarage.dev/assets3d/thumbs/manifest.json)、[发型](https://savegarage.dev/assets3d/thumbs/hair/manifest.json)、[车辆](https://savegarage.dev/assets3d/carpics/manifest.json)、[任务](https://savegarage.dev/assets3d/missions/manifest.json)和[卫星地图](https://savegarage.dev/assets3d/map/sat/meta.json)。网站可见客户端 IP 和图片路径。请求仅携带公开图片标识或地图瓦片编号，不发送存档、工作区路径、账号或凭据。已加载的图片保存在 XCSAVE_MODULE_DATA_DIR 下的 images 文件夹，可在停止模块后清除。断网仍可编辑，未缓存的在线图片可能缺失。

Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)

本模块是 Save Garage 的非官方修改版，未经 NotHGM 制作、审核或支持。2026-12-17 基于 [1.64.0 源码](https://github.com/NotHGM/save-garage/tree/81bd97797038f153862b645191b6e7fe57ac8841) 提取第五步 Edit，改为 [XC Save](https://betasave.xiaohaweb.com/docs/index.html) API 2 内嵌模块。修改版的 Python 与 JS 源码随包提供。许可及署名见 LICENSE、NOTICE 和 CREDITS.md，适用 GPL v3 及 NOTICE 附加条款。Python 3.12.10 Windows x64 嵌入版随包提供，许可见 runtime/LICENSE.txt。

ASAV 编解码和剧情结构校验来自 xcsaveps5/builtin_editor，感谢 Alfizari 提供 ASAV 格式相关参数。

## 安装

1. 使用 Windows x64 版 XC Save。最低版本 0.1.0，选择解密范围需要 0.1.5 或更高版本。更新前先保存并停止编辑器。
2. 将安装包 ZIP 拖入「模块管理」，核对版本、权限及摘要后安装。旧客户端可通过「开发者接入 → 打开模块目录」手动解压，确认文件层级为 gta6-story-editor/module.json。
3. 从游戏库选择 GTA VI 的对应地区版本和备份，或在存档库打开已导入的 PS5 备份，选择「GTA VI · 剧情存档编辑器」。只有加密镜像时，请先在 XC Save 完成导入。
4. 在顶部选择槽位。可以跨槽编辑，用底部修改清单复核，或撤销当前槽的未保存修改。点击「保存全部到工作区」并确认。保存后重新载入文件，关闭或停止前请确认保存成功。切换工作区前请先停止模块。
5. 需要传回时，回到 XC Save 检查差异并确认。仅本地工作区需在 XC Save 选择原 PS5 备份，使用「导入替换」，预览差异后再确认。请保留宿主原始备份，先在手动槽测试少量修改。自动存档可能在游戏下次保存时被覆盖。

## 范围

- PS5 剧情模式，匹配 PPSA01547、PPSA38500、PPSA29660。核对工作区 ID，仅从 workspace.json 列出的镜像目录读取 SARC 数字文件和 memory.dat，校验 JSAV v3 剧情结构及适用的 ASAV 完整性信息。请先在 XC Save 中导入整包 ZIP。
- 包含总览、金钱、武器和弹药、消耗品、衣橱和装备、NPC 换装、身体滑块、车库、统计、完成度、任务、世界、传送、全部统计、存档数据、奖杯、问题修复。任务等部分页面按上游设计只读。具体选项取决于存档分区、进度及上游校验。
- 仅提供本地编辑。配对、登录、PS5 镜像解密与加密、下载、备份和传回均由宿主负责。运行时仅在宿主分配的 127.0.0.1 端口提供服务。未包含自动更新、在线 3D 模型、本机模型导入、服装截图管理和跨会话草稿。少量原作提示保留英文或原应用流程用语。页面中的平台测试标记沿用原作记录。
- 只提交修改过的文件。工作区清单和文件内容发生冲突时拒绝覆盖。写入前先验证所有更改，在同目录回读临时文件，核对格式和剧情数据后替换，替换后再次核对文件，常规写入异常时尝试回滚。突然断电或强制终止可能中断多文件写入。不会重写 workspace.json、原始包、param.sfo、chives.dat 或修改主机。车库预设由模块数据目录保存。
- 仅通过合成数据和桌面端模块接口测试。未做真实 PS5 传回及游戏加载验证。大幅扩展存档时能否重新封装取决于宿主和原始模板容量。实验性选项、统计及底层数据编辑有损坏存档的风险。

## 验证

在工作区的副本中分别选择手动槽和自动槽，记录原余额，修改后先撤销，再编辑并保存。停止后重新打开同一工作区，核对金额及其他槽位。尝试在另一个副本上更改车牌，确认保存后再次载入，核对车牌。通过宿主差异视图检查只有预期槽位发生变化。
