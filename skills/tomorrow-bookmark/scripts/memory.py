"""Bounded local evidence. Only a verified outcome can complete a task."""
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess


def git_log(root):
    try:
        repo = next((p for p in (root, *root.parents) if (p / ".git").exists()), None)
    except OSError:
        return [], "无法访问 Git 目录，已使用本地记录"
    if not repo:
        return [], "未检测到 Git 仓库"
    exe = shutil.which("git")
    if not exe or Path(exe).resolve().is_relative_to(root):
        return [], "Git 不可用"
    args = [exe, "--no-pager", "--no-optional-locks", "-c", "core.fsmonitor=false",
            "log", "-40", "--no-show-signature", "--format=%H%x09%ct%x09%s"]
    if repo != root:
        args += ["--", "."]
    try:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
        result = subprocess.run(args, cwd=root, env=env, timeout=3, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            return [], "没有可读取的 Git 提交"
        rows = []
        for line in result.stdout.decode("utf-8", "replace").splitlines():
            parts = line.split("\t", 2)
            if len(parts) == 3 and re.fullmatch("[a-f0-9]{40,64}", parts[0]) and parts[1].isdigit():
                rows.append((parts[0], int(parts[1]), parts[0][:8] + " " + " ".join(parts[2].split())[:160]))
        return rows, "最近 40 条提交内" if len(rows) == 40 else ""
    except (OSError, subprocess.TimeoutExpired):
        return [], "Git 读取失败或超时"


def step_key(fields):
    text = "\n".join(fields.get(k, "").strip() for k in ("课题", "下一步"))
    return hashlib.sha256(text.encode()).hexdigest()


def remember(root, previous, fields, state):
    rows, _ = git_log(root)
    state["head"] = rows[0][0] if rows else ""
    events = previous.get("events", [])
    if not isinstance(events, list):
        events = []
    key = step_key(fields)
    if state["phase"] in ("done", "blocked"):
        events = events + [dict(day=datetime.now().date().isoformat(), key=key,
                                kind=state["phase"], result=state["message"][:1200],
                                pending=state["pending"][:600], next=state["next_step"][:600])]
    state["events"] = events[-80:]


def evidence(root, fields, state, files):
    rows, notice = git_log(root)
    head = rows[0][0] if rows else ""
    baseline = state.get("head")
    commits = []
    if baseline is not None and head and baseline != head:
        index = next((i for i, row in enumerate(rows) if row[0] == baseline), None)
        if index is None and baseline:
            notice = "Git 基线已变化或超出最近 40 条，需核对分支"
        commits = [row[2] for row in rows[:index]][:8]
    today = datetime.now().date()
    midnight = datetime.combine(today, datetime.min.time()).timestamp()
    now = datetime.now().timestamp()
    today_commits = [r[2] for r in rows if midnight <= r[1] <= now]
    modified = [p for p, (_, ts) in files.items() if midnight <= ts / 1e9 <= now]
    events = state.get("events", [])
    valid = [e for e in events if isinstance(e, dict) and isinstance(e.get("result"), str)
             and e.get("kind") in ("done", "blocked")] if isinstance(events, list) else []
    key = step_key(fields)
    latest = next((e for e in reversed(valid) if e.get("key") == key), {})
    done = [e["result"] for e in valid if e.get("day") == today.isoformat() and e["kind"] == "done"]
    if not done and state.get("phase") == "done" and state.get("recorded", 0) / 1e9 >= midnight:
        done = [state.get("message", "")]
    return dict(head=head, commits=commits, gitNote=notice, latest=latest,
                todayCommits=today_commits, modified=modified, done=done)


def enrich(info, data):
    fields, draft = info["fields"], info["draft"]
    phase = info["phase"]
    step = fields.get("下一步", "")
    if phase == "running":
        check = "本项目正在续接，请等待当前步骤结束。"
    elif phase == "done":
        check = "这一步已完成，已阻止重复执行。请先更新下一步。"
    elif info["missing"]:
        check = "缺少文件：" + "、".join(info["missing"])
    elif not info["canResume"]:
        check = "请先补齐课题和下一步。"
    elif phase == "blocked":
        check = "上次有卡点，先核对是否已解除，再执行。"
    elif phase == "stale" or info["partial"]:
        check = "项目已变化或只扫描了部分文件，续接前需复核是否已做完。"
    else:
        check = "未找到同一课题与步骤的完成记录。执行前仍需核对成果。"
    if data["commits"] and fields:
        label = "近期 Git 线索" if data["gitNote"] else "Git 变动"
        draft["进度"] = (draft["进度"] + " " + label + "（待核对）：" +
                        "；".join(data["commits"][:3])).strip()
    pending = "、".join(info["missing"]) or draft.get("待解决") or "未记录"
    def lines(values):
        return "\n".join("· " + v for v in values if v) or "暂无记录"
    edits = data["modified"]
    today = datetime.now().date().isoformat()
    daily = [today + " · " + info["project"], "已核实完成", lines(data["done"])]
    if fields.get("更新时间", "").startswith(today):
        daily.extend(["今日书签记录", fields.get("进度", "未记录")])
    if phase == "blocked" and info["message"] and info["message"] != pending:
        pending = info["message"] + "\n" + pending
    daily += ["当前卡点 / 待解决", pending,
             "今日 Git 提交（工作线索）", lines(data["todayCommits"]),
             f"今日修改过的文件（{len(edits)} 项，最多列 10 项）", lines(edits[:10]),
             "建议下一步", draft.get("下一步") or "先夹一枚书签"]
    if data["gitNote"]:
        daily.append(data["gitNote"])
    if info["partial"]:
        daily.append("文件扫描不完整，请核对关键材料。")
    context = ["项目：" + info["project"], "以下是工作交接资料，先核对现状，等待授权后再操作。",
               "课题：" + fields.get("课题", "未记录"), "原进度：" + fields.get("进度", "未记录"),
               "书签下一步：" + (step or "未记录"), "检查：" + check,
               "最近结果：" + (info["message"] or "未记录"), "待解决：" + pending,
               "建议下一步：" + (draft.get("下一步") or "待确认"),
               "变动路径：" + ("、".join(info["changed"]) or "暂无记录"),
               "Git 线索：" + ("；".join(data["commits"][:3]) or "暂无新增提交")]
    info.update(commits=data["commits"], gitNote=data["gitNote"], check=check,
                context="\n".join(context), daily="\n\n".join(daily))
    return info
