#!/usr/bin/env python3
"""Prepare AUR source packages or publish previously built recipes."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile(r"[a-z0-9][a-z0-9+_.-]*\Z")
SAFE_FILE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._+-]*\Z")


def run(*command, cwd=None, capture=False):
    return subprocess.run(command, cwd=cwd, text=True, check=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def copy_recipe(upstream, destination, patterns):
    for pattern in ["PKGBUILD", *patterns]:
        files = sorted(upstream.glob(pattern))
        if not files:
            raise ValueError(f"Missing upstream recipe input: {pattern}")
        for file in files:
            if file.is_symlink() or not file.is_file() or not SAFE_FILE.fullmatch(file.name):
                raise ValueError(f"Invalid recipe input: {file}")
            shutil.copyfile(file, destination / file.name)


def prepare(package, settings, destination):
    if recipe := settings.get("local_recipe"):
        copy_recipe(ROOT / recipe, destination, settings.get("include", []))
        info = run("makepkg", "--printsrcinfo", cwd=destination, capture=True)
        if info != (ROOT / recipe / ".SRCINFO").read_text():
            raise ValueError(f"{package}: regenerate .SRCINFO with makepkg --printsrcinfo")
        (destination / ".SRCINFO").write_text(info)
        version = read_version(destination / ".SRCINFO", package)
        print(f"Prepared {package} {version} from {recipe}", flush=True)
        return

    with tempfile.TemporaryDirectory(prefix="aur-upstream-") as work:
        upstream = Path(work) / "source"
        run("git", "clone", "--depth=1", "--", settings["upstream"], str(upstream))
        revision = run("git", "rev-parse", "HEAD", cwd=upstream, capture=True).strip()
        recipe = upstream / settings["recipe"]
        if not recipe.resolve().is_relative_to(upstream):
            raise ValueError(f"Recipe directory escapes upstream checkout: {recipe}")
        copy_recipe(recipe, destination, settings.get("include", []))

    pkgbuild = destination / "PKGBUILD"
    content = pkgbuild.read_text()
    previous_name = settings.get("upstream_name", package)
    pattern = r"^pkgname=" + re.escape(previous_name) + r"$"
    content, count = re.subn(pattern, f"pkgname={package}", content, flags=re.M)
    if count != 1:
        raise ValueError(f"Expected one pkgname={previous_name} in {pkgbuild}")
    if install := settings.get("install"):
        if not SAFE_FILE.fullmatch(install) or not (destination / install).is_file():
            raise ValueError(f"Invalid install script: {install}")
        content += f"\ninstall='{install}'\n"
    conflicts = settings.get("conflicts", [])
    content = re.sub(r"^# Maintainer:", "# Upstream maintainer:", content, flags=re.M)
    content = ("# Maintainer: Joshua Su <i@joshua.su>\n"
               f"# Recipe from {settings['upstream']}\n" + content)
    if conflicts:
        if not all(NAME.fullmatch(entry) for entry in conflicts):
            raise ValueError("Invalid conflict package name")
        content += "\nconflicts+=(" + " ".join(f"'{entry}'" for entry in conflicts) + ")\n"
    pkgbuild.write_text(content)

    info = run("makepkg", "--printsrcinfo", cwd=destination, capture=True)
    (destination / ".SRCINFO").write_text(info)
    version = read_version(destination / ".SRCINFO", package)
    print(f"Prepared {package} {version} from {revision}", flush=True)


def read_version(path, package):
    values = {}
    for line in path.read_text().splitlines():
        key, sep, value = line.strip().partition(" = ")
        if sep and key in {"pkgbase", "pkgname", "epoch", "pkgver", "pkgrel"}:
            if key in values:
                raise ValueError(f"Unexpected repeated {key} in {path}")
            values[key] = value
    if any(values.get(key) != package for key in ("pkgname", "pkgbase")):
        raise ValueError(f"Expected a single package named {package} in {path}")
    version = f"{values.get('epoch', '0')}:{values['pkgver']}-{values['pkgrel']}"
    if not re.fullmatch(r"\d+:[a-zA-Z0-9_.+]+-\d+(?:\.\d+)?", version):
        raise ValueError(f"Invalid package version: {version}")
    return version


def publish(package, settings, source):
    if (source / ".SRCINFO").is_symlink():
        raise ValueError(".SRCINFO must be a regular file")
    new_version = read_version(source / ".SRCINFO", package)
    with tempfile.TemporaryDirectory(prefix="aur-publish-") as work:
        target = Path(work) / package
        run("git", "clone", "--", f"ssh://aur@aur.archlinux.org/{package}.git", str(target))
        info = target / ".SRCINFO"
        old_version = read_version(info, package) if info.is_file() else None
        copy_recipe(source, target, [*settings.get("include", [])])
        shutil.copyfile(source / ".SRCINFO", info)
        run("git", "add", "--", "PKGBUILD", ".SRCINFO",
            *(file.name for pattern in settings.get("include", []) for file in source.glob(pattern)), cwd=target)
        # Remove tracked patches/install files previously managed by this recipe.
        for pattern in settings.get("include", []):
            for path in target.glob(pattern):
                if not (source / path.name).exists():
                    run("git", "rm", "--", path.name, cwd=target)
        if not run("git", "status", "--porcelain", cwd=target, capture=True):
            print(f"{package}: already up to date", flush=True)
            return
        if old_version is not None:
            comparison = int(run("vercmp", new_version, old_version, capture=True))
            if comparison <= 0:
                raise ValueError(f"{package}: upstream recipe changed without a version increase ({old_version} → {new_version})")
        run("git", "commit", "-m", f"Update {package} to {new_version}", cwd=target)
        # A normal fast-forward push prevents overwriting concurrent AUR changes.
        run("git", "push", "origin", "HEAD:refs/heads/master", cwd=target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "publish"))
    parser.add_argument("output", type=Path)
    parser.add_argument("packages", nargs="*")
    args = parser.parse_args()
    settings = tomllib.loads((ROOT / "packages.toml").read_text())["packages"]
    enabled = {name: recipe for name, recipe in settings.items() if recipe["enabled"]}
    selected = args.packages or list(enabled)
    for package in selected:
        if package not in enabled or not NAME.fullmatch(package):
            parser.error(f"package is not enabled: {package}")
        target = args.output / package
        if args.command == "prepare":
            target.mkdir(parents=True, exist_ok=False)
            prepare(package, enabled[package], target)
        elif enabled[package].get("publish", True):
            publish(package, enabled[package], target)
        else:
            print(f"{package}: publication disabled", flush=True)


if __name__ == "__main__":
    main()
