# 构建与上游同步

在 Windows x64 下使用 Python 3.12、Node.js 24、Git 和 Edge。所有命令都从仓库根目录运行。普通安装请直接下载 [Releases](https://github.com/XingChenwa/xcsave-gta6-editor/releases/latest) 里的模块 ZIP。

## 从已提交的模块构建

```powershell
New-Item -ItemType Directory -Force .work | Out-Null
Copy-Item tools/package*.json .work/
npm ci --prefix .work --ignore-scripts
python -B tests/test_sync.py
python -B tests/test_workspace.py
python -B tests/test_containers.py
python -B tests/test_gallery.py
python -B tools/package.py
node tests/browser.cjs
```

首次打包时，脚本会下载 Python 3.12.10 Windows 嵌入版并校验固定 SHA-256。输出在 `dist/`，包含安装包和校验文件。自动生成的测试工作区、运行时和发布包都不提交到仓库。

设置 `$env:TEST_GALLERY='1'` 可额外抽查线上图片。桌面端接入测试需要本机 XC Save 源码和 Go，使用独立目录和合成存档。

```powershell
./tests/host.ps1 -HostDir '你的 desktop-wails 目录'
$version = (Get-Content -Raw module/module.json | ConvertFrom-Json).version
./tests/host.ps1 -HostDir '你的 desktop-wails 目录' -Archive "dist/gta6-story-editor-$version-windows-amd64.zip"
```

## 上游更新

[检查上游的工作流](https://github.com/XingChenwa/xcsave-gta6-editor/actions/workflows/upstream.yml) 每 6 小时比对 NotHGM/save-garage 的 main 与 [当前固定版本](../tools/upstream.json)。可以通过 **Run workflow** 手动重建。工作流只有读取权限，使用一次性环境生成候选包和补丁。它不会改动分支、覆盖正式版或提交到 XC Save。

1. 打开成功的运行记录，下载并解压 `editor-candidate-*`。检查 `.work/candidate.patch` 和相关的上游提交。相同版本的手动重建可能产生空补丁。
2. 在干净的适配分支上执行 `git apply --check <补丁路径>`，确认后执行 `git apply <补丁路径>`。核对生成的模块版本、源码差异、图片索引及许可。
3. 运行上述测试并复核桌面端的槽位切换、保存与回读结果。确认后提交，在 Releases 发布匹配版本的 ZIP 和 SHA-256 文件。

需要在本地重新提取时，请在独立的干净副本中运行下面的命令。脚本会改写适配代码、版本与模块文件。若只想重建当前版本，在运行脚本前切换上游到 `tools/upstream.json` 记录的提交。

```powershell
git clone --depth=1 https://github.com/NotHGM/save-garage.git .work/upstream
python -B tools/sync.py
```

提取脚本按 Git 差异移动 Python 和 JavaScript 的提取范围。跨越边界的重写或许可变更会停止构建。自动检查无法识别全部语义变化，尤其要复核 `tools/extract.py`、`tools/trim.cjs`、`tools/shell.js` 和存档写入逻辑。请勿将上游 main 直接合并到 xc-save。
