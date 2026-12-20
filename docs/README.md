# 开发与维护

在仓库根目录运行 `uv sync --locked`，再运行 `uv run python -m better_bilibili.main` 启动客户端。

| 目录 | 内容 |
| --- | --- |
| `better_bilibili/core/` | 账号、内容解析、监控和下载队列 |
| `better_bilibili/ui/` | 主窗口、页面、控件和样式 |
| `better_bilibili/models/` | 数据模型与 SQLite 迁移 |
| `better_bilibili/workers/` | 后台解析和下载任务 |
| `better_bilibili/utils/` | 配置、资源定位和网络请求工具 |
| `tests/` | 使用 `uv run python -m pytest -q tests` 执行回归测试 |
| `scripts/` | 使用 `uv run python scripts/build_icon.py` 生成图标 |
| [screenshots](screenshots/README.md) | 开发预览图说明 |
| `build/` | PyInstaller 本地构建缓存 |
| `dist/` | 当前客户端目录和完整 ZIP，仅保存在本地 |

发布前按[打包说明](../README.md#Windows-发布与自检)执行离屏自检。制作压缩包时保留整个 `Better-Bilibili/` 目录及其中的 `_internal/`。
