# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>

"""The example in the README is complete: it works with only the files shown."""

import re
from pathlib import Path

import pytest

from ci_containers import cli
from ci_containers.config import ROOT

# A line which starts with the path of the file, and the block with its content.
FILE = re.compile(
    r"^`([^`\n]+)`, [^\n]*:\n\n```\w+\n(.*?)^```$", re.MULTILINE | re.DOTALL
)


def test_readme_example(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    files = FILE.findall(text)
    assert len(files) == 3
    for name, content in files:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(content, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    command = re.search(r"^\.\./ci-containers/generate (.*)$", text, re.MULTILINE)
    assert command
    assert cli.main([*command[1].split(), "--docker", "true"]) == 0
    assert cli.main(["generate"]) == 0
    for distro, base, package in (
        ("debian", "debian:trixie-slim", "libssl-dev"),
        ("fedora", "fedora:45", "openssl-devel"),
    ):
        dockerfile = tmp_path / f"build/myproject-{distro}/Dockerfile"
        lines = dockerfile.read_text(encoding="utf-8").splitlines()
        assert f"FROM {base}" in lines
        assert {"gcc", "git", package} <= {line.strip(" \\") for line in lines}
        assert ("ENV TZ=Europe/Berlin" in lines) == (distro == "debian")
