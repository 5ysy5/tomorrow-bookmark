# 🐾 小猫书签 · Tomorrow Bookmark

**今天说「帮我夹个书签」，明天说「翻到书签」，就能找回上次停下来的地方。**

[看演示](#简单演示) · [快速安装](#交给-agent-安装) · [快速上手](#快速上手) · [使用指南](docs/使用指南.md) · [版本记录](https://github.com/5ysy5/tomorrow-bookmark/releases) · [反馈问题](https://github.com/5ysy5/tomorrow-bookmark/issues)

小猫书签是给 Codex、DeepSeek Harness 等工具用的 Agent Skill。它把项目进度、卡点和下一步保存在项目目录里。即使换了聊天或工具，只要能打开同一份项目，就可以先核对记录，再接着做。

**使用前请先安装 [Python 3.9 或更高版本](https://www.python.org/downloads/)。** 日常书签只用 Python 标准库，无需 Anaconda。Windows 桌面小猫可选。

## 简单演示

以「春日读书会」为例。今天选好了三篇短篇，明天要为第一篇写两个讨论问题。两段动图来自小猫书签的本地面板，点击可放大。

| ① 保存进度，换个工具接着做 | ② 更新进度，看看改了什么 |
| :--- | :--- |
| [![点击夹个书签，填写进度、待解决事项和下一步，保存后查看跨工具交接文本](docs/demo-save.gif)](docs/demo-save.gif) | [![核对智能更新草稿，保存后展开历史书签，查看新旧进度和下一步的差异](docs/demo-history.gif)](docs/demo-history.gif) |
| 选好书目后，点 **夹个书签**，写下还没定的讨论时间和下一步。保存后点 **跨工具续接**，就能预览可复制的交接文本。 | 两个问题写好并核实后，点 **智能更新**，核对草稿再保存。打开 **历史书签**，可以看到下一步从「写两个讨论问题」变成了「整理主持提纲」。 |

## 使用前提

- 使用支持本地 Skill、文件读写和终端命令的 **Agent**，例如 Codex 或 DeepSeek Harness。
- 在 Agent 使用的终端运行 `python --version`，确认 **Python 版本至少为 3.9**。Windows 也可用 `py -3 --version`，macOS 或 Linux 可用 `python3 --version`。
- 查看面板需要本机浏览器，读取提交记录需要 Git。Windows 桌宠另需 [PyQt5](#桌面小猫)。

## 交给 Agent 安装

把下面这段话复制给 Agent 即可。

```text
请先检查 Python 3.9+，再从 https://github.com/5ysy5/tomorrow-bookmark 安装小猫书签。
检查技能内容，将 skills/tomorrow-bookmark 整个目录放到 ~/.agents/skills/tomorrow-bookmark。
如果已有同名技能，请先比较差异，保留本地改动，避免重复安装。
完成后核对 SKILL.md 和资源文件，告诉我安装位置。不要自动安装依赖或启动桌宠。
```

也可以[下载 Skill 压缩包](https://github.com/5ysy5/tomorrow-bookmark/releases/download/v0.1.0-beta/tomorrow-bookmark.zip)，把它交给 Agent，让它检查并将包内的 `tomorrow-bookmark` 文件夹放进 `~/.agents/skills/`。

<details>
<summary><b>手动安装、仅当前项目使用或更新已有版本</b></summary>

[Codex](https://developers.openai.com/codex/skills/) 和默认配置的 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/skills.md) 可以共用一份技能。按使用范围选一处即可。

| 使用范围 | 安装后应能找到 |
| --- | --- |
| 当前用户的所有项目 | `~/.agents/skills/tomorrow-bookmark/SKILL.md` |
| 仅当前项目 | `<项目根目录>/.agents/skills/tomorrow-bookmark/SKILL.md` |

手动安装时复制完整技能目录，确保 `SKILL.md` 直接放在 `tomorrow-bookmark` 下。只用 Codex 时，也可以让 `$skill-installer` 从本仓库的 `skills/tomorrow-bookmark` 路径安装。

更新前先退出桌宠、关闭面板，把旧技能备份到技能搜索目录之外，再替换原位置的技能文件夹。项目里的书签和历史可以留在原处。

</details>

安装后新开一次聊天，在目标项目中说「翻到书签」。第一次使用时，小猫会提示还没有书签。如果 Agent 没有识别技能，请重启宿主并查看[安装排查](docs/使用指南.md#排查)。

## 快速上手

### 在聊天里试一次

**第一步 · 收工前夹一枚书签**

> 帮我夹个书签。论文初稿已经写完，第三节还有两条引用没核实。下次先核对这两条引用。

**第二步 · 在新聊天里打开同一项目，先查看进度**

> 翻到书签，告诉我上次停在哪里。先核对第三节有没有改动，暂时不要改文件。

**第三步 · 确认后只做下一步**

> 从书签继续。只核对第三节的两条引用，列出依据。缺少原文的地方标为待确认。

「翻到书签」只查看。「从书签继续」会先检查任务有没有完成、材料是否齐全。完成后说「智能更新书签」，把已核实的结果和下一步保存下来。

### 常用指令

| 想做什么 | 可以直接说 |
| --- | --- |
| 先看更新建议，不写入文件 | 帮我预览智能更新草稿，先不要保存。 |
| 找回上次的计划 | 对比当前书签和上一版，看看下一步有什么变化。 |
| 汇总今天的工作 | 小猫今日总结，列出已核实的成果和还没解决的问题。 |
| 换到另一个工具 | 生成跨工具交接，给我一段可以复制的上下文。 |
| 打开演示里的界面 | 打开小猫书签。 |

### 桌面小猫

在 Windows 上，使用运行技能的同一个 Python 环境安装可选依赖。

```bash
python -m pip install PyQt5==5.15.11
```

然后说「打开桌面小猫」。单击看状态，双击打开书签，右键切换项目、开始专注或退出。小猫打盹表示已保存，歪头表示有变化待核对或遇到卡点，抱花表示当前步骤已有完成记录。

![桌面小猫的右键菜单，可切换项目、更新书签和查看历史](docs/projects.png)

[查看完整面板截图](docs/bookmark-panel.png) · [桌宠交互与常见问题](docs/使用指南.md#桌面和面板)

## 数据与隐私

| 项目中的文件 | 保存的内容 |
| --- | --- |
| `BOOKMARK.md` | 当前课题、进度、待解决事项、下一步和更新时间 |
| `.tomorrow-bookmark.json` | 文件变化、Git 基线和续接结果 |
| `.bookmark-history/` | 保存新版本前归档的旧书签 |

- 文件变化和 Git 提交是核对进度的线索。恢复历史书签只改变书签，项目代码保持原样。
- 在聊天中可由当前 Agent 续接。面板里确认执行续接需要已登录的 Codex CLI，可能修改项目文件。没有 CLI 时可以复制交接文本。
- 公开项目或分享交接文本前，请检查私密内容。跨设备需要自行同步文件。卸载时退出桌宠并移除技能目录即可，项目书签会保留。[了解数据与安全](SECURITY.md)

## 反馈与贡献

欢迎通过 [GitHub Issues](https://github.com/5ysy5/tomorrow-bookmark/issues) 反馈使用场景、安装问题或功能建议。

遇到安装问题时，请附上操作系统、Agent 名称、Python 版本和脱敏后的报错信息。

[贡献指南](CONTRIBUTING.md) · [技能说明](skills/tomorrow-bookmark/SKILL.md) · [发布流程](docs/RELEASE.md) · [第三方说明](THIRD_PARTY.md)

作者 [@5ysy5](https://github.com/5ysy5) · [GPL-3.0](LICENSE)
