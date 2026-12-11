# 发布 Skill

1. 从干净检出运行贡献指南中的测试和打包命令。确认 README 开头列明 Python 3.9+ 为必需环境，桌宠依赖单列。检查插画、截图与依赖来源。
2. 解压 `dist/tomorrow-bookmark.zip` 到临时项目的 `.agents/skills/`。核对 `tomorrow-bookmark/SKILL.md`，确认只读查询不会生成项目文件。分别测试新建、续接和历史。
3. 仓库公开后，用户可将仓库链接和 README 的安装话术交给 Agent。推送 v 开头的版本标签后，从 Actions 下载构建产物，解开外层归档，将内层 `tomorrow-bookmark.zip` 和 `SHA256SUMS.txt` 附到对应的 GitHub Release。工作流没有发布权限。
4. 正式发布前在实际支持的宿主中验证发现和更新。不要将个人项目、运行环境或独立应用程序放进发行包。
