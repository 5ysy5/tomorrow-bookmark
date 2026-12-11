"""Build a reproducible, source-only Agent Skill archive."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "tomorrow-bookmark"
FILES = [
    "SKILL.md", "agents/openai.yaml", "LICENSE",
    "ui/index.html", "ui/rainy-window.png", "ui/spring-trellis.png",
    *("scripts/" + n + ".py" for n in ("bookmark", "desktop", "deskmenu", "memory", "panel", "startup")),
    *("assets/" + n + ".png" for n in ("cat-interactions", "cat-states", "desktop-cat", "lift",
                                        "sakura-cat", "spring-bookmark")),
]


def build(dest):
    if (SKILL / "LICENSE").read_bytes() != (ROOT / "LICENSE").read_bytes():
        raise ValueError("Skill and repository license differ")
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "tomorrow-bookmark.zip"
    with ZipFile(path, "w") as archive:
        for name in sorted(FILES):
            source = SKILL / name
            if source.resolve() != source or not source.is_file():
                raise ValueError(f"Missing or redirected file: {name}")
            entry = ZipInfo(SKILL.name + "/" + name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, source.read_bytes(), compress_type=ZIP_DEFLATED)
    with ZipFile(path) as archive:
        if archive.testzip() or len(archive.namelist()) != len(set(FILES)):
            raise ValueError("Archive validation failed")
    checksum = sha256(path.read_bytes()).hexdigest()
    (dest / "SHA256SUMS.txt").write_bytes(f"{checksum}  {path.name}\n".encode("ascii"))
    return path


if __name__ == "__main__":
    print(build(ROOT / "dist"))
