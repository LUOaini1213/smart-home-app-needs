"""一条命令从仓库里的标签重算全部结果、说明和网页。不联网，不需要大模型和评论原文。"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    steps = [["score.py", "explore"], ["score.py", "choose"], ["analyze.py"], ["build_docs.py"]]
    if (ROOT / "data" / "gold" / "blind.csv").exists():
        steps.insert(2, ["score.py", "blind"])
    for s in steps:
        subprocess.run([sys.executable, str(ROOT / "scripts" / s[0]), *s[1:]], check=True)


if __name__ == "__main__":
    main()
