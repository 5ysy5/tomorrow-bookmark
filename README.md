# 🐾 小猫书签 · Tomorrow Bookmark

作者 [@5ysy5](https://github.com/5ysy5) · [使用指南](docs/使用指南.md) · [下载 Skill](https://github.com/5ysy5/tomorrow-bookmark/releases/download/v0.1.0-beta/tomorrow-bookmark.zip)

今天在 Codex 说「帮我夹个书签」，明天用 DeepSeek Harness 打开同一项目，说「翻到书签」，就能找回进度、卡点和下一步。

## 使用前提

**请先安装 [Python 3.9 或更高版本](https://www.python.org/downloads/)，并确保 Agent 能调用它。** 无需安装 Anaconda 或独立的小猫书签应用。技能不会自动安装 Python。

在 Agent 使用的终端运行 `python --version`。Windows 也可以用 `py -3 --version`，macOS 或 Linux 可用 `python3 --version`。如果命令找不到或版本低于 3.9，请先安装或切换 Python，再重新打开 Agent。

| 功能 | 所需环境 |
| --- | --- |
| 书签、历史、智能更新、每日总结和聊天续接 | 支持 [Agent Skills](https://agentskills.io/specification) 且能运行本地命令、读写项目的 Agent，以及 Python 3.9+ 标准库 |
| 浏览器面板 | 可打开本机页面的浏览器 |
| 桌面小猫（可选） | Windows 图形桌面和 PyQt5。在同一 Python 环境运行 `python -m pip install PyQt5==5.15.11` |
| Git 提交线索、面板执行续接（可选） | 前者需 Git，后者需已登录的 Codex CLI。直接在 Harness 聊天中续接无需 Codex CLI |

## 交给 Agent 安装

把下面这段话发给能操作本地文件的 Codex 或 DeepSeek Harness。

> 请先确认能调用 Python 3.9+，再从 https://github.com/5ysy5/tomorrow-bookmark 安装小猫书签。检查技能内容，将 skills/tomorrow-bookmark 整个目录放入我的 ~/.agents/skills/tomorrow-bookmark。已有同名技能时先比较并保留本地改动。完成后核对 SKILL.md 和资源文件，报告安装位置，不自动安装依赖或启动桌宠。

也可以直接把发布包 `tomorrow-bookmark.zip` 发给 Agent，说「请检查这个压缩包，将其中的 tomorrow-bookmark 文件夹安装到 ~/.agents/skills/。不要覆盖已有技能」。

| 使用范围 | 安装后的文件位置 |
| --- | --- |
| 当前用户，多个 Agent 共用 | `~/.agents/skills/tomorrow-bookmark/SKILL.md` |
| 仅当前项目 | `<项目根目录>/.agents/skills/tomorrow-bookmark/SKILL.md` |

这两个位置适用于 [Codex](https://developers.openai.com/codex/skills/) 和使用默认配置的 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/skills.md)。选一处即可。宿主自定义了搜索目录时以实际配置为准。Codex 也可用 `$skill-installer` 指定仓库和路径 `skills/tomorrow-bookmark` 单独安装。新开聊天检查技能列表，尚未显示时重启宿主。

## 在项目中试用

![小猫书签的春日读书会示例，展示进度、待解决事项与下一步](docs/bookmark-panel.png)

| 对 Agent 说 | 小猫书签会做什么 |
| --- | --- |
| 帮我夹个书签 | 保存课题、进度、卡点和一个具体的下一步 |
| 翻到书签 | 只读查看，核对记录是否仍适用 |
| 智能更新书签 | 对照文件变化、Git 提交和已验证结果，保留旧版本 |
| 从书签继续 | 核对是否已经完成，再由当前 Agent 接手这一步 |
| 对比历史书签 / 小猫今日总结 | 查看版本差异或今日成果与卡点 |
| 生成跨工具交接 | 生成可复制的项目上下文 |
| 打开小猫书签 / 打开桌面小猫 | 按需打开本机浏览器面板或 Windows 悬浮白猫 |

![小猫书签多项目菜单](docs/projects.png)

## 数据与卸载

- 书签脚本读写项目里的 `BOOKMARK.md`。换工具时只需打开同一目录。跨设备需要自行同步项目文件。
- 安装技能不会打开窗口、修改 PATH、添加启动项或注册钩子。卸载时只移除技能目录，项目书签保留。

[使用指南](docs/使用指南.md) · [隐私与安全](SECURITY.md) · [贡献指南](CONTRIBUTING.md) · [发布流程](docs/RELEASE.md) · [第三方说明](THIRD_PARTY.md) · [GPL-3.0](LICENSE)
