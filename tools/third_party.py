"""Collects the license texts of every library built into NotchType.

Usage: python tools/third_party.py THIRD-PARTY-LICENSES.txt
"""
import json
import pathlib
import subprocess
import sys

meta = json.loads(subprocess.check_output(["cargo", "metadata", "--format-version", "1", "--locked"]))
used = {node["id"] for node in meta["resolve"]["nodes"]}
texts = {}
for package in sorted(meta["packages"], key=lambda p: p["name"]):
    if package["id"] not in used or package["name"] == "notchtype":
        continue
    label = f'{package["name"]} {package["version"]} ({package["license"] or "see text"})'
    folder = pathlib.Path(package["manifest_path"]).parent
    files = [f for f in sorted(folder.iterdir()) if f.is_file() and f.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE"))]
    body = "\n\n".join(f.read_text("utf-8", "replace").strip() for f in files) or "(no license file in the package)"
    texts.setdefault(body, []).append(label)

with open(sys.argv[1], "w", encoding="utf-8") as out:
    out.write("NotchType uses the libraries below. Slint is used under its Royalty-free license.\n")
    for body, labels in texts.items():
        out.write("\n" + "=" * 78 + "\n" + "\n".join(labels) + "\n\n" + body + "\n")