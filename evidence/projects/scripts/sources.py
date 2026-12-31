"""Make offline project trees as data. Never import or install a project here."""

import csv
import hashlib
import json
import shutil
import stat
import sys
import tarfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

CATALOG = json.loads((Path(__file__).resolve().parents[1] / "sources.json").read_text())
PROJECTS = {row["name"]: row for row in CATALOG["projects"]}
SIZE = 16_000_000


def fetch(cache, item, name):
    target = cache / name
    if not target.exists():
        with urlopen(item["source"], timeout=90) as response:
            data = response.read(SIZE + 1)
        if len(data) > SIZE or hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"wrong download for {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(data)
    if hashlib.sha256(target.read_bytes()).hexdigest() != item["sha256"]:
        raise ValueError(f"wrong cache entry for {name}")
    return target


def published(cache):
    source = fetch(cache, CATALOG["index"], "Minimized.csv")
    with source.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    for item in PROJECTS.values():
        if "pair" in item:
            row = rows[item["row"] - 2]
            if (
                row["Project_Name"].lower() != item["name"]
                or row["Project_Hash"] != item["revision"]
                or row["Project_URL"].removesuffix(".git")
                != "https://github.com/" + item["repo"]
                or [row["Polluter_or_Setter"], row["Test_id"]] != item["pair"]
                or row["OD_Type"] != "victim"
                or row["Detected"] != "True"
            ):
                raise ValueError(f"citation disagrees for {item['name']}")


def write(root, parts, content):
    if not parts or any(s in ("", ".", "..") or "\\" in s for s in parts):
        raise ValueError("unexpected member name")
    dest = root.joinpath(*parts)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as stream:
        shutil.copyfileobj(content, stream)


def source(cache, item, root, tests_only=False):
    tar = fetch(cache, item, item["name"] + "/source.tar.gz")
    with tarfile.open(tar, "r:gz") as archive:
        members = archive.getmembers()
        if (
            sum(m.size for m in members) > 80_000_000
            or len(members) > 20_000
            or len({m.name.split("/")[0] for m in members}) != 1
        ):
            raise ValueError("unexpected source archive")
        for member in members:
            if member.isdir():
                continue
            parts = member.name.split("/")[1:]
            if tests_only and parts[:1] != ["tests"]:
                continue
            if not member.isfile():
                # No symlinks. The only needed alias is copied below.
                if not member.issym() or item["name"] not in ("ljson", "configparse"):
                    raise ValueError("unexpected special file")
                continue
            with archive.extractfile(member) as stream:
                write(root, parts, stream)


def wheel(cache, package, root):
    item = CATALOG["wheels"][package]
    path = fetch(cache, item, "wheels/" + item["filename"])
    with zipfile.ZipFile(path) as archive:
        if sum(info.file_size for info in archive.infolist()) > 80_000_000:
            raise ValueError("unexpected wheel size")
        for info in archive.infolist():
            if info.is_dir():
                continue
            parts = info.filename.split("/")
            if stat.S_ISLNK(info.external_attr >> 16) or parts[0].endswith(".data"):
                raise ValueError("wheel needs an install step")
            with archive.open(info) as stream:
                write(root, parts, stream)


def prepare(cache, out):
    published(cache)
    out.mkdir()
    for name, entry in PROJECTS.items():
        dest = out / name
        dest.mkdir()
        source(cache, entry, dest)
        if "tests" in entry:
            source(cache, entry["tests"], dest, tests_only=True)
        if name == "configparse":
            shutil.copytree(dest / "src", dest / "configparse")
        for package in entry.get("dependencies", []):
            wheel(cache, package, dest / "vendor")
        paths = entry["pair"] if "pair" in entry else [entry["module"]]
        for node in paths:
            if not (dest / node.split("::")[0]).is_file():
                raise ValueError(f"missing {name} {node}")
        print(name, entry["revision"])


if __name__ == "__main__":
    prepare(*map(Path, sys.argv[1:]))
