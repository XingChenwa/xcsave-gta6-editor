# 构建与上游同步

构建和同步使用 Python 3.12、Node.js 24 和 Git。浏览器测试在 Windows 上使用 Edge，在 macOS 上使用 Playwright WebKit。以下命令都从仓库根目录运行。普通安装请直接下载 [Releases](https://github.com/XingChenwa/xcsave-gta6-editor/releases/latest) 里的模块 ZIP。

## 在 Windows 构建全部安装包

```powershell
New-Item -ItemType Directory -Force .work | Out-Null
Copy-Item tools/package*.json .work/
npm ci --prefix .work --ignore-scripts
python -B -m unittest discover -s tests
python -B tools/package.py
$version = (Get-Content -Raw module/module.json | ConvertFrom-Json).version
$packages = (Get-ChildItem "dist/gta6-story-editor-$version-*.zip").FullName
python -B tests/package_smoke.py @packages
node tests/browser.cjs "dist/gta6-story-editor-$version-windows-amd64.zip"
```

打包默认在 `dist/` 生成 `windows-amd64`、`darwin-arm64`、`darwin-amd64` 三组 ZIP 和 SHA-256。可重复传入 `--target` 只生成指定目标。源码清单使用 `python`，各发布包由打包脚本单独设置入口。三包共用 ID、版本和 `platforms: ["ps5"]`。保留这一声明也能让 XC Save 1.0.20 起的客户端识别本模块并提供 PC 兼容副本。

Windows 包直接从校验过的 Python 3.12.10 嵌入版 ZIP 写入 `runtime/`，首次构建会下载到 `.work/python.zip`。Mac 包通过 `python3 -I -B server.py` 启动，只依赖 Python 3.9 或更高版本的标准库。两份 Mac ZIP 内容相同，按商店架构分别命名。只构建 Mac 包无需下载 Windows 运行时。自动生成的测试工作区、运行时和发布包都不提交到仓库。

## 在 Mac 构建并测试本机安装包

```sh
mkdir -p .work
cp tools/package*.json .work/
npm ci --prefix .work --ignore-scripts
node .work/node_modules/playwright-core/cli.js install webkit
case "$(uname -m)" in
  arm64) target=darwin-arm64 ;;
  x86_64) target=darwin-amd64 ;;
  *) exit 1 ;;
esac
python3 -B tools/package.py --target "$target"
version=$(python3 -c 'import json; print(json.load(open("module/module.json"))["version"])')
archive="dist/gta6-story-editor-$version-$target.zip"
python3 -B tests/package_smoke.py "$archive"
python3 -B -m unittest discover -s tests
node tests/browser.cjs "$archive"
```

`package_smoke.py` 在含中文和空格的临时路径解压 ZIP，使用模拟 PC 兼容副本测试启动、保存和进程重启。Windows 上测试 Mac ZIP 时用当前 Python 模拟入口。Mac 上使用清单指定的 `python3`。发布前还需在两种架构的 Mac 上分别用 XC Save 实际安装和停止模块，检查从访达启动时能否找到解释器。

## 桌面端接入测试

设置 `$env:TEST_GALLERY='1'` 可额外抽查线上图片。桌面端接入测试需要本机 XC Save 源码和 Go，使用独立目录和合成存档。

```powershell
./tests/host.ps1 -HostDir '你的 desktop-wails 目录'
$version = (Get-Content -Raw module/module.json | ConvertFrom-Json).version
./tests/host.ps1 -HostDir '你的 desktop-wails 目录' -Archive "dist/gta6-story-editor-$version-windows-amd64.zip"
```

## 上游更新

验证正式版时，在 **Run workflow** 中勾选 **Test the pinned editor release instead of upstream main**。这会使用 `tools/upstream.json` 的提交和仓库内的图片索引重新生成模块，检查与提交内容是否一致。未勾选时仍跟踪上游 main。

[检查上游的工作流](https://github.com/XingChenwa/xcsave-gta6-editor/actions/workflows/upstream.yml) 每 6 小时比对 NotHGM/save-garage 的 main 与 [当前固定版本](../tools/upstream.json)。可以通过 **Run workflow** 手动重建。工作流在 Windows 生成三份候选包和补丁，分别在 Windows、Apple 芯片和 Intel Mac 的运行器中测试对应 ZIP。核对全部任务状态后再发布。工作流不会改动分支、覆盖正式版或提交到 XC Save。

1. 打开成功的运行记录，下载并解压 `editor-candidate-*`。检查 `.work/candidate.patch` 和相关的上游提交。相同版本的手动重建可能产生空补丁。
2. 在干净的适配分支上执行 `git apply --check <补丁路径>`，确认后执行 `git apply <补丁路径>`。核对生成的模块版本、源码差异、图片索引及许可。
3. 运行上述测试并复核桌面端的槽位切换、保存与回读结果。确认后提交，在 Releases 发布匹配版本的 ZIP 和 SHA-256 文件。

需要在本地重新提取时，请在独立的干净副本中运行下面的命令。脚本会改写适配代码、版本与模块文件。若只想重建当前版本，在运行脚本前切换上游到 `tools/upstream.json` 记录的提交。

```powershell
git clone --depth=1 https://github.com/NotHGM/save-garage.git .work/upstream
python -B tools/sync.py
```

提取脚本按 Git 差异移动 Python 和 JavaScript 的提取范围。跨越边界的重写或许可变更会停止构建。自动检查无法识别全部语义变化，尤其要复核 `tools/extract.py`、`tools/trim.cjs`、`tools/shell.js` 和存档写入逻辑。请勿将上游 main 直接合并到 xc-save。
