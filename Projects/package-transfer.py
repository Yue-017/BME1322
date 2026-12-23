"""Build a portable source archive without local credentials or applicant data."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT.parent / "MSCompass-Integrated.zip"
ROOT_FILES = {"README.md", "CHANGELOG-TRANSFER.md", "Start-MSCompass.cmd", "Configure-MSCompass-Key.cmd",
              "启动申请助手.bat", "launch-integrated.ps1", "start.ps1", "study.ps1", "package-transfer.py",
              "data.md", "ai-usage.md", "report.md", "report.html", "workspace-architecture.svg", "Start-8502.cmd", "本地运行与排查.md",
              "proposal.md", "system-architecture.png", ".gitignore"}
EXTENSIONS = {".py", ".js", ".html", ".json", ".md", ".csv", ".svg"}


def main():
    files = [ROOT / name for name in ROOT_FILES if (ROOT / name).is_file()]
    for directory in ("src", "tests", "figures", "results"):
        for path in (ROOT / directory).rglob("*"):
            relative = path.relative_to(ROOT)
            excluded = {"private", "__pycache__", "rerun", "cache", ".git", ".pytest_cache"}
            if path.is_file() and path.suffix.lower() in EXTENSIONS and not excluded.intersection(relative.parts):
                files.append(path)
    with ZipFile(OUTPUT, "w", ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.write(path, "Projects/" + path.relative_to(ROOT).as_posix())
    print(f"{OUTPUT} ({len(files)} files)")


if __name__ == "__main__":
    main()
