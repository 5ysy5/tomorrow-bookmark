"""Project-local checkpoint state, with a read-only query and Codex reminder hook."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.parse import unquote, urlsplit

if __name__ == "__main__" and sys.version_info < (3, 9):
    raise SystemExit("小猫书签需要 Python 3.9 或更高版本。请先安装或切换 Python。")
import memory

BOOK = "BOOKMARK.md"
STATE = ".tomorrow-bookmark.json"
HISTORY = ".bookmark-history"
VERSION = re.compile(r"([0-9]{19})-([0-9a-f]{64})")
FIELDS = ("课题", "进度", "待解决", "下一步", "更新时间")
LINE = re.compile(r"^\s*[-*]\s*(课题|进度|待解决|下一步|更新时间)\s*[：:]\s*(.*)$")
IGNORE = {".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__",
          ".pytest_cache", ".mypy_cache", ".next", ".idea", ".cache", "dist", "build"}
LIMIT = 3000


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data):
    if path.is_symlink():
        raise ValueError("请先确认书签目录中的符号链接。")
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".bookmark-", delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def project_key(root):
    return digest(os.path.normcase(str(root.resolve())).encode())[:24]


@contextmanager
def lock(root, prefix="cat-bookmark-"):
    # The OS releases the lock even when the server is interrupted.
    path = Path(tempfile.gettempdir()) / (prefix + project_key(root) + ".lock")
    with path.open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("这个项目正在保存或续接，请稍后再试。") from exc
        yield


def activity(root):
    return lock(root, "cat-resume-")


def running(root):
    if not (Path(tempfile.gettempdir()) / ("cat-resume-" + project_key(root) + ".lock")).exists():
        return False
    try:
        with activity(root):
            return False
    except ValueError:
        return True


def read_book(root):
    return read_document(root / BOOK)


def read_document(path):
    if path.is_symlink():
        raise ValueError("请使用项目内的普通 BOOKMARK.md 文件。")
    if not path.exists():
        return "", {}, ""
    if path.stat().st_size > 524288:
        raise ValueError("书签超过 512 KB，请先检查文件。")
    data = path.read_bytes()
    raw = data.decode("utf-8-sig")
    fields = {}
    for line in raw.splitlines():
        match = LINE.match(line)
        if match:
            fields[match[1]] = match[2].strip()
    return raw, fields, digest(data)


def history_dir(root):
    folder = root / HISTORY
    if folder.is_symlink() or folder.resolve() != root.resolve() / HISTORY:
        raise ValueError("历史目录必须位于项目内，不能指向其他位置。")
    return folder


def read_version(root, version):
    match = VERSION.fullmatch(version) if isinstance(version, str) else None
    if not match:
        raise ValueError("无效的历史版本编号。")
    raw, fields, checksum = read_document(history_dir(root) / (version + ".md"))
    if checksum != match[2] or not fields or not raw.lstrip().startswith("# 研究书签"):
        raise ValueError("历史书签缺失或内容已被改动，无法恢复。")
    return raw, fields


def history(root, page=1):
    if page < 1:
        raise ValueError("页码从 1 开始。")
    folder = history_dir(root)
    versions = sorted((f.stem for f in folder.glob("*.md") if VERSION.fullmatch(f.stem)), reverse=True)
    start = (page - 1) * 10
    items, damaged = [], 0
    current = read_book(root)[1]
    for version in versions[start:start + 10]:
        try:
            _, fields = read_version(root, version)
            archived = datetime.fromtimestamp(int(version[:19]) / 1e9).astimezone()
            items.append({"id": version, "fields": fields,
                          "diff": {k: [fields.get(k, ""), current.get(k, "")] for k in FIELDS[:-1]
                                   if fields.get(k) != current.get(k)},
                          "archived": archived.isoformat(timespec="seconds")})
        except (ValueError, OSError, OverflowError):
            damaged += 1
    return {"items": items, "page": page, "more": start + 10 < len(versions),
            "total": len(versions), "damaged": damaged}


def replace_book(root, data, revision):
    if len(data) > 524288:
        raise ValueError("书签超过 512 KB，请缩短内容后重试。")
    path = root / BOOK
    if path.is_symlink() or (root / STATE).is_symlink():
        raise ValueError("请先确认项目中的书签文件路径。")
    previous = path.read_bytes() if path.exists() else None
    if (digest(previous) if previous is not None else "") != revision:
        raise ValueError("书签刚刚发生变化，请重新核对。")
    if previous is not None and previous != data:
        folder = history_dir(root)
        folder.mkdir(exist_ok=True)
        atomic_write(folder / f"{time.time_ns()}-{revision}.md", previous)
    atomic_write(path, data)
    try:
        record(root, digest(data), "saved", previous=read_state(root, revision))
    except (OSError, ValueError):
        if path.exists() and path.read_bytes() == data:
            if previous is None:
                path.unlink()
            else:
                atomic_write(path, previous)
        raise


def scan(root):
    files = {}
    partial = False
    def skipped(error):
        nonlocal partial
        partial = True

    for folder, dirs, names in os.walk(root, onerror=skipped):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if d not in IGNORE and not (base == root and d == HISTORY)
                         and not (base / d).is_symlink()
                         and not getattr(os.path, "isjunction", lambda _: False)(base / d))
        for name in sorted(names):
            if name.startswith(".bookmark-") or (base == root and name in (BOOK, STATE)):
                continue
            if len(files) >= LIMIT:
                return files, True
            path = base / name
            try:
                if path.is_symlink():
                    continue
                info = path.stat()
                files[path.relative_to(root).as_posix()] = [info.st_size, info.st_mtime_ns]
            except OSError:
                partial = True
    return files, partial


def read_state(root, revision):
    path = root / STATE
    if path.is_symlink() or not path.exists() or path.stat().st_size > 4000000:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if (isinstance(data, dict) and data.get("revision") == revision and revision
                and isinstance(data.get("files"), dict)):
            return data
    except (ValueError, OSError):
        pass
    return {}


def smart_draft(fields, state, phase, missing, changed):
    draft = {key: fields.get(key, "") for key in FIELDS[:-1]}
    message = state.get("message", "")
    suggestion = state.get("next_step", "")
    if phase == "done":
        progress = message or "已完成「" + draft["下一步"] + "」。"
        if progress not in draft["进度"]:
            draft["进度"] = (draft["进度"] + " " + progress).strip()
        draft["待解决"] = state.get("pending") or "还需确认下一步。"
        draft["下一步"] = suggestion or "复核本次成果，确定下一项任务。"
    elif phase == "blocked":
        if missing:
            issue = "缺少 " + "、".join(missing)
            draft["待解决"] = issue
            prefix = "补齐或修正资料路径后，"
            if not draft["下一步"].startswith(prefix):
                draft["下一步"] = prefix + draft["下一步"]
        else:
            draft["待解决"] = state.get("pending") or message or draft["待解决"]
            draft["下一步"] = suggestion or draft["下一步"]
    elif phase == "stale":
        context = "、".join(changed[:2])
        review = (f"需核对 {context} 等 {len(changed)} 项变动对下一步的影响。" if changed
                  else "需核对 Git 变动对下一步的影响。")
        if review not in draft["待解决"]:
            draft["待解决"] = (draft["待解决"] + " " + review).strip()
    return draft


def status(root):
    # Compare resolved links against the same canonical root, including Windows short paths.
    root = root.resolve()
    raw, fields, revision = read_book(root)
    state = read_state(root, revision)
    files, partial = scan(root)
    changed = []
    if state:
        before = state["files"]
        changed = sorted(key for key in files.keys() | before.keys() if files.get(key) != before.get(key))
        partial = partial or state.get("partial", False)
    elif revision:
        baseline = (root / BOOK).stat().st_mtime_ns
        try:
            stamp = datetime.fromisoformat(fields.get("更新时间", "").replace("Z", "+00:00"))
            baseline = int(stamp.timestamp() * 1e9)
        except (ValueError, OverflowError, OSError):
            pass
        changed = [name for name, (_, modified) in files.items() if modified > baseline]
    missing = []
    for ref in re.findall(r"\]\(([^)\n]+)\)", fields.get("下一步", "")):
        try:
            link = urlsplit(ref.strip("<> "))
            if link.scheme or link.netloc or not link.path:
                continue
            path = (root / unquote(link.path)).resolve()
            if path.is_relative_to(root) and not path.exists():
                missing.append(path.relative_to(root).as_posix())
        except (ValueError, OSError, RuntimeError):
            partial = True

    usable = bool(fields.get("课题") and fields.get("下一步"))
    editable = not revision or (raw.lstrip().startswith("# 研究书签") and bool(fields))
    data = memory.evidence(root, fields, state, files)
    phase = state.get("phase", "saved")
    if phase == "saved" and data["latest"].get("kind") == "done":
        result = data["latest"]
        phase = "done"
        state = dict(state, message=result["result"], pending=result.get("pending", ""),
                     next_step=result.get("next", ""))
    if not revision:
        phase = "empty"
    elif phase != "done" and (not usable or missing or phase == "blocked" or
                               fields.get("待解决", "").startswith(("受阻", "缺少前置"))):
        phase = "blocked"
    elif (changed or data["commits"]) and phase != "done":
        phase = "stale"
    if running(root):
        phase, editable = "running", False
    fingerprint = digest((json.dumps(files, sort_keys=True) + data["head"]).encode())
    token = digest((revision + phase + fingerprint + str(state.get("recorded", ""))).encode())
    return memory.enrich({"project": root.name, "fields": fields, "phase": phase, "editable": editable,
            "draft": smart_draft(fields, state, phase, missing, changed),
            "revision": revision, "token": token, "changed": changed[:4], "count": len(changed),
            "partial": partial, "missing": missing[:4], "message": state.get("message", ""),
            "canResume": usable and not missing and phase not in ("done", "running"),
            "legacy": bool(revision and not state)}, data)


def record(root, revision, phase, message="", next_step="", pending="", previous=None):
    if not revision or read_book(root)[2] != revision:
        raise ValueError("书签已更改，请重新打开并核对。")
    files, partial = scan(root)
    state = dict(revision=revision, phase=phase, files=files, partial=partial,
                 message=message, next_step=next_step, pending=pending, recorded=time.time_ns())
    memory.remember(root, previous if previous is not None else read_state(root, revision),
                    read_book(root)[1], state)
    atomic_write(root / STATE, json.dumps(state, ensure_ascii=False).encode())


def save(root, fields, revision, token=None, *, version=None):
    with lock(root):
        raw, current, actual = read_book(root)
        if actual != revision:
            raise ValueError("书签已在其他地方更新，请刷新后核对。")
        if actual and (not raw.lstrip().startswith("# 研究书签") or not current):
            raise ValueError("BOOKMARK.md 已有其他用途，保留原文件。")
        if token is not None and status(root)["token"] != token:
            raise ValueError("生成草稿后项目已有变化，请取消并重新核对。")
        if version is not None:
            raw, fields = read_version(root, version)
        values = {}
        for key in FIELDS[:-1]:
            value = fields.get(key, "")
            if version is not None and not value:
                continue
            if not isinstance(value, str) or not value.strip() or len(value) > 8000:
                raise ValueError("请填写" + key + "，每项最多 8000 字。")
            values[key] = " ".join(value.splitlines()).strip()
        values["更新时间"] = datetime.now().astimezone().isoformat(timespec="seconds")
        lines = (raw or "# 研究书签\n\n").splitlines()
        seen = set()
        for index, line in enumerate(lines):
            match = LINE.match(line)
            if match:
                key = match[1]
                if key in seen:
                    raise ValueError("书签中有重复字段，请先核对。")
                seen.add(key)
                lines[index] = f"- {key}：{values[key]}"
        lines.extend(f"- {key}：{values[key]}" for key in FIELDS if key not in seen)
        data = ("\n".join(lines) + "\n").encode()
        replace_book(root, data, actual)


def restore(root, version, revision, token=None):
    if not version:
        raise ValueError("请选择要恢复的版本。")
    save(root, {}, revision, token, version=version)


def reminder(root, event):
    name = event.get("hook_event_name")
    if name == "UserPromptSubmit":
        prompt = event.get("prompt", "").strip()
        if ("书签" in prompt or not re.search(
                r"(今天就到这[里儿]?|先到这[里儿]?|明天继续|下次再继续|准备收工|收工了?|先休息了|晚安)[啦吧哦了。！!~\s]*$", prompt)):
            return {}
    elif name != "PreCompact":
        return {}
    info = status(root)
    if (info["phase"] == "saved" and not info["partial"] and
            time.time() - (root / BOOK).stat().st_mtime < 600):
        return {}
    # Deduplicate across end-of-chat and automatic compaction, without storing prompts.
    key = digest((project_key(root) + event.get("session_id", "") + info["token"]).encode())
    marker = Path(tempfile.gettempdir()) / ("cat-reminder-" + key)
    try:
        marker.touch(exist_ok=False)
    except FileExistsError:
        return {}
    cause = "上下文将压缩" if name == "PreCompact" else "准备收工"
    return {"systemMessage": f"🐾 {cause}，可以说「帮我夹个书签」保存本次进度。"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["status", "open", "hook", "save", "done", "blocked",
                                           "history", "restore", "suggest", "daily", "context", "check"])
    parser.add_argument("--view", choices=["edit","smart","history","resume","daily","context"])
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--revision", default="")
    parser.add_argument("--message", default="")
    parser.add_argument("--next-step", default="")
    parser.add_argument("--pending", default="")
    parser.add_argument("--token")
    parser.add_argument("--version")
    parser.add_argument("--page", type=int, default=1)
    args = parser.parse_args()
    root = args.project.resolve(strict=True)
    if args.action == "open":
        from panel import serve
        serve(root, args.view)
        return
    if args.action == "hook":
        try:
            output = reminder(root, json.load(sys.stdin))
        except (OSError, ValueError, TypeError):
            output = {}
        print(json.dumps(output))
        return
    if args.action == "history":
        print(json.dumps(history(root, args.page), ensure_ascii=False))
        return
    if args.action == "restore":
        restore(root, args.version, args.revision, args.token)
    elif args.action == "save":
        save(root, json.load(sys.stdin), args.revision, args.token)
    elif args.action in ("done", "blocked"):
        with lock(root):
            record(root, args.revision, args.action, args.message, args.next_step, args.pending)
    info = status(root)
    if args.action in ("daily", "context", "check"):
        print(info[args.action])
        return
    if args.action == "suggest":
        info = {key: info[key] for key in ("draft", "phase", "changed", "revision", "token")}
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
