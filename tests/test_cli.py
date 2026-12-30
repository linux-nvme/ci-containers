# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""The commands, with a small project, and the example."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from ci_containers import build, cli
from ci_containers.config import ROOT, Image, Kind, load_config

from .conftest import LoadProject, image, tool, write_yaml

EXAMPLE_DIR = ROOT / "examples/projects"
EXAMPLE = load_config(EXAMPLE_DIR)


@pytest.fixture
def checkout(
    load_project: LoadProject, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Path:
    """A directory with a small project, main() uses it."""
    load_project(
        images=[
            image(distros=["debian", "fedora"]),
            image(name="tooled", tools=["t"]),
            image(
                name="disk-{distro}",
                kind="containerdisk",
                bundles=["base"],
                distros=["debian", "tumbleweed"],
            ),
        ],
        tools={"t": tool(binaries=["a", "b"])},
    )
    monkeypatch.setattr(cli, "SHARED_DIR", tmp_path / "config")
    monkeypatch.setattr(cli, "DEFAULT_CONFIG", tmp_path / "config/projects")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def docker(checkout: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Log the calls of Docker."""
    log = checkout / "docker.log"
    script = checkout / "docker"
    script.write_text(
        f'#!/bin/sh\necho "$*" >> "{log}"\n[ "$1" != create ] || echo cid\n'
        f'[ "$1" != "$FAIL" ] || exit 3\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setenv("DOCKER", str(script))
    return log


def calls(log: Path) -> list[str]:
    """The Docker commands, without their arguments."""
    lines = log.read_text(encoding="utf-8").splitlines()
    return [line.split()[0] for line in lines]


@pytest.mark.parametrize("img", EXAMPLE.images, ids=lambda img: img.name)
def test_render(img: Image) -> None:
    text = build.render(img)
    assert f'org.opencontainers.image.title="{img.name}"' in text
    lines = [line.strip(" \\") for line in text.splitlines()]
    if img.kind != "containerdisk":
        assert f"FROM {img.base_image}" in lines
        assert set(img.packages) <= set(lines)
    for binary in img.binaries:
        assert f"bin/{binary} " in text


def test_example_is_complete() -> None:
    """Pull requests build the example, so it needs all there is in distros.yaml."""
    images = {(img.distro, img.kind, img.arch) for img in EXAMPLE.images}
    for name, distro in EXAMPLE.distros.items():
        expected = {(name, Kind.CROSS, arch) for arch in distro.get("cross", {})}
        # The container of a distro with cross arches is only the base of those.
        if "container" in distro and not expected:
            expected.add((name, Kind.CONTAINER, ""))
        if "containerdisk" in distro or "vm_image" in distro:
            expected.add((name, Kind.CONTAINERDISK, ""))
        assert expected <= images
    assert any(img.tools for img in EXAMPLE.images)


def test_install_scripts_exist() -> None:
    for img in EXAMPLE.images:
        if img.kind == "containerdisk" and not img.vm_image:
            assert (build.INSTALL_DIR / f"{img.distro}.sh").is_file()


@pytest.mark.usefixtures("checkout")
def test_list(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["list", "--project", "proj", "--kind", "container"]) == 0
    names = [line.split()[0] for line in capsys.readouterr().out.splitlines()]
    assert names == ["proj-debian", "proj-fedora", "tooled"]


@pytest.mark.usefixtures("checkout")
def test_list_hides_staging(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["list"]) == 0
    assert "staging" not in capsys.readouterr().out


@pytest.mark.usefixtures("checkout")
def test_no_match(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["list", "--name", "nope"]) == 1
    assert capsys.readouterr().err == "error: no image matches the given options\n"


@pytest.mark.usefixtures("checkout")
@pytest.mark.parametrize("command", ["matrix", "cleanup"])
def test_matrix_is_one_line(command: str, capsys: pytest.CaptureFixture[str]) -> None:
    """The workflows write it to $GITHUB_OUTPUT."""
    assert cli.main([command]) == 0
    out = capsys.readouterr().out
    assert out.count("\n") == 1
    assert json.loads(out)


def test_build(docker: Path) -> None:
    assert cli.main(["build", "--name", "proj-fedora"]) == 0
    assert calls(docker) == ["build"]
    assert (docker.parent / "build/proj-fedora/Dockerfile").is_file()


def test_build_with_tool(docker: Path) -> None:
    """The staging image first, then the tool, then the image."""
    assert cli.main(["build", "--name", "tooled"]) == 0
    assert calls(docker) == [
        "build",
        "create",
        "cp",
        "start",
        "cp",
        "cp",
        "rm",
        "build",
    ]


def test_build_no_tools(docker: Path) -> None:
    assert cli.main(["build", "--no-tools", "--name", "tooled"]) == 0
    assert calls(docker) == ["build"]


@pytest.mark.usefixtures("checkout")
@pytest.mark.parametrize(
    ("distro", "grow", "base_image", "packages"),
    [
        ("debian", [], "disks/debian:13", ["git", "make"]),
        ("tumbleweed", ["--grow", "/dev/sda3", "2G"], "disks/tumbleweed:1", ["git"]),
    ],
)
def test_prepare_containerdisk(
    monkeypatch: pytest.MonkeyPatch,
    distro: str,
    grow: list[str],
    base_image: str,
    packages: list[str],
) -> None:
    commands: list[list[str]] = []
    monkeypatch.setattr(
        build, "run", lambda *cmd, **_: commands.append([str(arg) for arg in cmd])
    )
    assert cli.main(["prepare", "--name", f"disk-{distro}"]) == 0
    assert commands == [
        [
            str(ROOT / "scripts/build-containerdisk.sh"),
            *grow,
            base_image,
            str(ROOT / f"config/containerdisks/{distro}.sh"),
            f"build/disk-{distro}/{distro}-proj.qcow2",
            *packages,
        ]
    ]


@pytest.mark.usefixtures("checkout")
@pytest.mark.parametrize(
    ("name", "directory", "missing"),
    [
        ("proj-fedora", "TEMPLATE_DIR", "Dockerfile.fedora.j2"),
        ("disk-debian", "INSTALL_DIR", "debian.sh"),
    ],
)
def test_missing_file(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    directory: str,
    missing: str,
) -> None:
    monkeypatch.setattr(build, directory, Path("none"))
    assert cli.main(["prepare", "--name", name]) == 1
    error = f"error: image '{name}': none/{missing} is missing\n"
    assert capsys.readouterr().err == error


def test_tool_no_image(docker: Path) -> None:
    assert cli.main(["tool", "--no-image", "t", "debian"]) == 0
    assert calls(docker) == ["create", "cp", "start", "cp", "cp", "rm"]


def test_failed_tool(docker: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The exit code is that of Docker, and the container is removed."""
    monkeypatch.setenv("FAIL", "start")
    assert cli.main(["tool", "--no-image", "t", "debian"]) == 3
    assert calls(docker) == ["create", "cp", "start", "rm"]


def test_docker_missing(docker: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["build", "--docker", "no-such-cmd", "--name", "proj-fedora"]) == 1
    assert "no-such-cmd" in capsys.readouterr().err


def test_other_config(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The projects of another repository, the files are created there."""
    projects = checkout / "other/projects"
    projects.mkdir(parents=True)
    write_yaml(projects / "x.yaml", {"version": 1, "images": [image(name="x")]})
    monkeypatch.chdir(checkout / "other")
    assert cli.main(["--config", "projects", "list"]) == 0
    assert capsys.readouterr().out.split()[:2] == ["x", "x"]
    assert cli.main(["--config=projects", "generate"]) == 0
    assert (checkout / "other/build/x/Dockerfile").is_file()


def test_missing_config(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--config", "nope", "list"]) == 1
    assert (
        capsys.readouterr().err
        == "error: nope: no such directory, set it with --config\n"
    )


@pytest.mark.parametrize("args", [["--help"], ["build", "-h"]])
def test_help_without_projects(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as e:
        cli.main(args)
    assert e.value.code == 0
    assert "usage:" in capsys.readouterr().out


def test_launcher(tmp_path: Path) -> None:
    """./generate works from any directory."""
    result = subprocess.run(
        [sys.executable, ROOT / "generate", "--config", EXAMPLE_DIR, "list"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=True,
    )
    assert result.stdout
