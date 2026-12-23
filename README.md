# Better-Bilibili 本地媒体工作台

## React 桌面界面（非商业预览）

界面部分改编自 [anYuJia/better-douyin](https://github.com/anYuJia/better-douyin/tree/b80a4453f3a0935af2bbce4909d706a24cf04177)，Copyright (c) 2024-present anYuJia。上游样式、首页及光晕组件适用 [Better Douyin Non-Commercial License](frontend/LICENSE)。保留原许可与署名，商业用途请联系原作者。

安装 Node.js 及 uv 后，在项目根目录构建并启动。

~~~powershell
npm --prefix frontend ci
npm --prefix frontend run build
uv run --locked python -m better_bilibili.main
~~~

通过 Qt WebEngine 加载本地构建产物，由 QWebChannel 连接原有的 B 站页面与服务。登录、下载确认和监控编辑沿用原生对话框。修改前端源码后重新执行构建。未构建时自动使用原生界面，也可加 `--native` 切回。打包前先构建前端，spec 会收集页面资源和原许可。自检成功时日志包含 `React UI loaded`。

在「设置 → 下载配置 → 保存位置」选择目录或输入完整路径，点击旁边的「保存」或按回车。看到保存成功提示后，重启仍会使用该目录。已入队任务沿用原路径，旧文件不会移动。

项目源码位于 `better_bilibili/`，测试位于 `tests/`，辅助脚本位于 `scripts/`。详见 [维护说明](docs/README.md)。

使用 uv 和 Python 3.12。在仓库根目录运行以下命令。

~~~sh
uv sync --locked
uv run python -m better_bilibili.main
~~~

也可以用 `uv run python better_bilibili/main.py` 启动。测试命令为 `uv run python -m pytest -q`，无显示器时设置环境变量 QT_QPA_PLATFORM=offscreen。

首页进入 UP主主页，输入 UID、空间链接或直接跳转到空间的 b23.tv 短链，选择排序后点击解析。可全选本页、跨页勾选或清空选择。切换 UP 主或退出会清空选择。仅支持公开投稿，遇到 412 请稍后再试。资料接口不可用时仅显示投稿作者或 UID。

Qt AppDataLocation 下保存 app.db、config.json 和 window.ini。新安装默认下载到应用数据目录下的 downloads。设置默认值为并发 2、1080p、监控间隔 15 分钟。已有配置保留原值。FFmpeg 可指定可执行文件、所在目录或留空自动从 PATH 查找。

在 UP主主页选择投稿后点击批量下载。每次选择一个分P编号，适用于本批所有视频。下载对话框中的 Cookie 仅用于本批任务。设置中的 Cookie 使用 keyring 存入系统凭据库，可在设置中清除。清除凭据不会中断已入队的任务。请仅下载有权保存的内容。

我的下载可暂停、继续、取消、重试和删除记录。进度按当前媒体流计算，音视频分开下载时百分比会重新开始。暂停和取消在下载回调处生效，合并阶段可能先完成。继续时 yt-dlp 尝试复用临时文件。重启后未完成任务暂停，需手动继续并按需重新输入 Cookie。取消和删除不清理文件。每个任务单独保存路径，Video.local_path 指向最近完成的文件。

## 个人列表

点击侧栏底部「未登录」，默认用哔哩哔哩客户端扫码并在手机上确认，也可切换到 Cookie 登录并粘贴本人 SESSDATA 或完整 Cookie。登录验证通过后使用系统凭据库存储，启动时自动校验。点击昵称可进入账号设置或退出本机账号。进入点赞视频或收藏视频，点击刷新列表。点赞页显示接口返回的最近点赞记录，收藏页可选择自建收藏夹。勾选后点击下载选中，会使用已保存的 Cookie，也可在下载对话框中临时覆盖。

## 自动监控

在「监控」添加数字 UID 或完整空间链接，选择 5～60 分钟的间隔、画质和自动下载。默认首次成功检测仅建立基线。新规则默认开启自动下载。勾选首次补下只下载最新 1 个视频，之后按自动下载开关执行。自动下载使用当前下载目录和规则画质，默认第 1 P。检测失败保留旧基线。立即检测可在暂停时手动执行一次。

关闭窗口后程序在可用的系统托盘中继续运行。托盘菜单可显示窗口、开始或暂停监控、彻底退出。没有系统托盘时关闭窗口直接退出。全局暂停状态会保留，启动时对运行中的规则立即补检。未读红点可在通知页通过「全部标为已读」清除。

用户主页的监控按钮与监控页同步。暂停全部不会删除单条规则，取消监控不会删除已有下载。
 
## 搜索、推荐和直播

「搜索」可选视频或 UP 主。选择 UP 主后输入纯数字可直达 UID 对应的主页。「推荐视频」使用 B 站热门列表。两个页面的批量下载仅针对本页，翻页会清空选择。

「直播」支持按房间号或 UID 查询。添加后保存在本机，每 2 分钟轮询，检测到开播时写入通知，跟随全局监控暂停。关闭启动恢复选项后，下次启动需手动恢复。「好友」中的最近更新取自本机投稿监控记录。

下载配置中的封面、字幕和弹幕选项用于新建任务，实际可用内容由视频与账号权限决定。通知页可打开已完成的本地文件或进入作者主页。「高级设置」可检测 FFmpeg 并打开日志目录。活动日志包含任务标题和状态，写入 logs/app.log，每天午夜后首次写入时轮转，保留 14 个备份。

## Windows 发布与自检

使用 Windows x64、Python 3.12 和 uv。在仓库根目录用 PowerShell 执行以下命令。默认使用项目内的图标，修改图稿后运行 `uv run python scripts/build_icon.py` 可重新生成。

~~~powershell
uv sync --locked
$env:BB_FFMPEG_DIR = Split-Path (Get-Command ffmpeg.exe).Source
uv run --locked pyinstaller Better-Bilibili.spec
$process = Start-Process .\dist\Better-Bilibili\Better-Bilibili.exe -ArgumentList '--self-test' -PassThru -Wait
$process.ExitCode
Get-Content "$env:APPDATA\Better-Bilibili-SelfTest\logs\app.log" -Tail 4
~~~

指定的目录需同时包含 ffmpeg.exe 与 ffprobe.exe。留空 BB_FFMPEG_DIR 可构建外置 FFmpeg 版本。发布整个 dist/Better-Bilibili 目录，保留 _internal。程序不显示控制台。若已有同名构建，请先关闭旧版并备份需要保留的文件。自检使用独立的 Better-Bilibili-SelfTest 数据目录，成功时退出码为 0。请同时核对日志中的 FFmpeg 路径与 Windows 凭据后端。

- 默认用户数据位于 %APPDATA%\Better-Bilibili。首次启动在新目录没有 app.db 时，从旧 AppLocalDataLocation 备份数据库，复制缺失的 config.json 和 window.ini。旧目录保持原样，既有下载目录设置继续生效。升级前先退出旧版本。
- 文件使用 UP主名/北京时间发布日期_BV号_标题.mp4，后续分 P 追加 _P2 等标记，同名文件追加序号。音频模式保留原音频容器。未完成的分片位于下载目录的 .partial 子目录。封面、字幕、弹幕与媒体同名存放。
- 清晰度为上限，取决于视频与账号权限。进度和 ETA 针对当前流，悬浮栏显示最近上报的任务，悬停查看详情。临时下载错误最多再尝试两次，间隔 1 秒和 2 秒。遇到 412 请等待，登录失效可点击底部「登录 / 重新登录」后重试任务。

### 故障排查清单

1. **缺少 DLL**。确认已完整解压，检查 _internal 下的 python312.dll、Qt6Core.dll 和 Qt6Widgets.dll 及安全软件隔离记录。核对 x64 架构和 Microsoft Visual C++ 2015–2022 x64 运行库。查看 build/Better-Bilibili/warn-Better-Bilibili.txt，避免从非官方来源单独下载 DLL。
2. **Qt 插件异常**。在 _internal 中递归查找 platforms/qwindows.dll 和 imageformats/qwebp.dll。检查环境中的 QT_PLUGIN_PATH、QT_QPA_PLATFORM_PLUGIN_PATH 和 QT_QPA_PLATFORM 是否指向其他 Qt 安装或测试环境。排查时可将 spec 中 console 改为 True，设置 $env:QT_DEBUG_PLUGINS='1' 后重新打包并从终端启动。
3. **FFmpeg 未找到**。先检查设置中的显式路径，清空后依次查找 exe 旁的 bin、exe 目录、包内 bin、包内根目录及 PATH。运行 .\_internal\bin\ffmpeg.exe -version 和 .\_internal\bin\ffprobe.exe -version 验证可执行性。若使用动态链接版本，还需随附其依赖 DLL。
4. **yt-dlp 提取器异常**。使用内嵌 Python API，无需 yt-dlp.exe。核对自检日志中的 BiliBili 提取器，确认通过 uv sync --locked 同步开发依赖并使用仓库 spec 构建。登录后访问仍受限时检查账号权限和日志，避免重复请求。

## 0.3.0 播放与监控

- 点击视频封面或「我的下载」中的播放按钮，打开与主窗口同尺寸的播放器。空格切换播放和暂停，F 切换全屏，Esc 关闭。在线播放优先使用已下载的第一分 P，未命中时先缓存并合并最高 720p 的第一分 P，关闭时清理临时文件。长视频需要等待，并需要足够的临时磁盘空间。
- DASH 下载先请求 4 MiB，确认服务器支持字节范围后最多三路并发获取后续分段。已有断点或不支持范围请求时使用 yt-dlp 常规下载。实际速度受带宽和媒体服务器影响。
- 「监控中心」展示已启用作者、检测状态和最近活动。「作者管理」中可新增或编辑规则，「自动设置」可暂停或恢复调度。最近活动保留本次运行最多 100 条，启动时以数据库中每位作者的最后一次检测填充。

## 0.3.1 收藏夹与作者监控

- 在「收藏视频 → 收藏夹」浏览账号创建的收藏夹。卡片显示封面和作品总数，未设置封面时显示文件夹图标。
- 在「监控 → 作者管理」添加 UID 或空间链接。顶部的轮询间隔、画质和自动下载用于新增作者，作者间隔用于错开同批检测。修改既有规则请点击作者右侧的铅笔图标。
- 后台与手动解析共用系统凭据库中的 B 站登录态。遇到 HTTP 412、429 或接口 -352 时，保留投稿基线，暂停监控请求约 15 分钟。恢复时间写入配置，重启仍生效。若持续受限，请等待服务恢复并检查账号状态。
