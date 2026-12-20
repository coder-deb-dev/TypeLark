"""Collects the license texts of every library built into NotchType.

Usage: python tools/third_party.py THIRD-PARTY-LICENSES.txt

Some libraries name their license but don't ship its text. For those, the
standard text is added. The script fails if any library is left without one.
"""
import json
import pathlib
import subprocess
import sys

TARGETS = ["x86_64-pc-windows-msvc", "aarch64-apple-darwin", "x86_64-apple-darwin"]
NAMES = ("LICENSE", "LICENCE", "COPYING", "NOTICE")
SLINT = "LicenseRef-Slint-Royalty-free-2.0"
MIT = """Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""


def read(files):
    return "\n\n".join(f.read_text("utf-8", "replace").strip() for f in files)


def license_files(package):
    folder = pathlib.Path(package["manifest_path"]).parent
    found = [f for f in sorted(folder.iterdir()) if f.name.upper().startswith(NAMES)]
    files = [f for f in found if f.is_file()]
    if not files:
        files = [f for d in found if d.is_dir() for f in sorted(d.iterdir()) if f.is_file()]
    if SLINT in (package["license"] or ""):
        # Slint offers a choice of licenses. This is the one NotchType uses.
        files = [f for f in files if f.name.startswith(SLINT)]
    return files


packages = {}
for target in TARGETS:
    command = ["cargo", "metadata", "--format-version", "1", "--locked", "--filter-platform", target]
    meta = json.loads(subprocess.check_output(command))
    used = {node["id"] for node in meta["resolve"]["nodes"]}
    packages.update({p["id"]: p for p in meta["packages"] if p["id"] in used and p["name"] != "notchtype"})
packages = sorted(packages.values(), key=lambda p: (p["name"], p["version"]))

standard = {"MIT": MIT}
for package in packages:
    for file in license_files(package):
        text = read([file])
        if "Apache License" in text[:200] and "END OF TERMS AND CONDITIONS" in text:
            standard.setdefault("Apache-2.0", text)
        if "Boost Software License - Version 1.0" in text[:200]:
            standard.setdefault("BSL-1.0", text)

texts = {}
missing = []
for package in packages:
    license = package["license"] or ""
    label = f'{package["name"]} {package["version"]} ({license or "see text"})'
    body = read(license_files(package))
    if not body:
        choices = license.replace("(", " ").replace(")", " ").replace("/", " ").split()
        name = next((n for n in standard if n in choices), None)
        if name is None:
            missing.append(label)
            continue
        label += f'\n    by {", ".join(package["authors"]) or "its authors"}, {package["repository"] or "crates.io"}'
        body = f"These packages contain no license text of their own. This is the standard {name} text.\n\n{standard[name]}"
    texts.setdefault(body, []).append(label)

if missing:
    sys.exit("No license text found for:\n" + "\n".join(missing))

with open(sys.argv[1], "w", encoding="utf-8") as out:
    out.write("NotchType uses the libraries below. Slint is used under its Royalty-free license.\n")
    out.write("It also contains the Rust standard library (MIT OR Apache-2.0), by the Rust project contributors.\n")
    for body, labels in texts.items():
        out.write("\n" + "=" * 78 + "\n" + "\n".join(labels) + "\n\n" + body + "\n")
print(f"{len(packages)} libraries, {len(texts)} different license texts")
