from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path


def run(root: Path) -> dict[str, object]:
    files = sorted(
        path
        for path in root.rglob("*.py")
        if ".figurechange-venv" not in path.parts and "__pycache__" not in path.parts
    )
    checked = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8-sig")
        ast.parse(source, filename=relative, feature_version=(3, 8))
        checked.append(relative)
    return {
        "version": "2.9.0",
        "pythonGrammar": "3.8",
        "filesChecked": len(checked),
        "files": checked,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        result = {"ok": True, **run(root)}
        status = 0
    except Exception as error:
        result = {"ok": False, "error": str(error)}
        status = 1
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8", newline="\n")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
