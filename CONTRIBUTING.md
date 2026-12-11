# 参与开发

需要 Python 3.9+。唯一可分发技能在 `skills/tomorrow-bookmark/`。保持该目录独立可用，脚本从自身路径定位资源，明确区分技能目录和项目目录。使用虚构数据和临时项目测试。

在仓库根目录运行以下命令。桌宠测试可在独立开发环境里用 `python -m pip install -r requirements.txt` 准备可选依赖。

```sh
python -B -m unittest discover -s tests -v
python -B tools/package_skill.py
```

检查新文件是否需要纳入打包白名单。勿提交书签、历史、凭证、个人路径、缓存和编译产物。改动技能入口时请验证仅复制技能目录也可用。
