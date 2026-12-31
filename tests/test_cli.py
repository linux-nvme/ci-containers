# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""The commands, with a small project, and the example."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from ci_containers import build, cli
from ci_containers.config import ROOT, Image, Kind, load_config

from .conftest import LoadProject, image, tool

EXAMPLE_DIR = ROOT / "examples"
EXAMPLE = load_config(EXAMPLE_DIR)


@pytest.fixture
def checkout(
    load_project: LoadProject, monkeypatch: pytest.MonkeyPatch, config_dir: Path
) -> Path:
    """A repository with a small project, main() uses it."""
    load_project(
        images=[
            image(distros=["debian", "fedora"]),
            image(name="tooled", tools=["t"]),
            image(name="own", distros=["other"], bundles=["base"]),
            image(
                name="disk-{distro}",
                kind="containerdisk",
                bundles=["base"],
                distros=["debian", "tumbleweed", "other"],
            ),
        ],
        tools={"t": tool(binaries=["a", "b"])},
    )
    monkeypatch.chdir(config_dir)
    return config_dir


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
            script = ROOT / f"scripts/containerdisks/{img.distro}.sh"
            assert build.install_script(img) == script


def test_family_files(checkout: Path, load_project: LoadProject) -> None:
    """A version uses the files of its family, until it has its own."""
    config = load_project(
        images=[
            image(name="c-{distro}", distros=["debian-12"]),
            image(name="d-{distro}", kind="containerdisk", distros=["debian-12"]),
        ]
    )
    container, disk = config.images
    assert "apt-get" in build.render(container)
    assert build.install_script(disk) == ROOT / "scripts/containerdisks/debian.sh"

    (checkout / "containerdisks").mkdir()
    for name in "debian", "debian-12":
        template = checkout / f"templates/Dockerfile.{name}.j2"
        template.write_text(f"# {name} {{{{ image.family }}}}", encoding="utf-8")
        (checkout / f"containerdisks/{name}.sh").touch()
        assert build.render(container) == f"# {name} debian"
        script = checkout / f"containerdisks/{name}.sh"
        assert build.install_script(disk).resolve() == script


def test_render_quotes(load_project: LoadProject) -> None:
    """The shell and Docker see the values as they are in the config."""
    config = load_project(
        images=[image(name="a", description='"x" $HOME \\', bundles=["b"])],
        bundles={"b": {"debian": ["gcc>=14", "make=4.4-1", "$(id)"]}},
        labels={"l": "$x"},
    )
    lines = [line.strip(" \\") for line in build.render(config.images[0]).splitlines()]
    assert {"'gcc>=14'", "make=4.4-1", "'$(id)'", 'l="\\$x"'} <= set(lines)
    assert r'org.opencontainers.image.description="\"x\" \$HOME \\"' in lines


@pytest.mark.usefixtures("checkout")
def test_list(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["list", "--project", "proj", "--kind", "container"]) == 0
    names = [line.split()[0] for line in capsys.readouterr().out.splitlines()]
    assert names == ["proj-debian", "proj-fedora", "tooled", "own"]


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
            str(ROOT / f"scripts/containerdisks/{distro}.sh"),
            f"build/disk-{distro}/{distro}-proj.qcow2",
            *packages,
        ]
    ]


@pytest.mark.parametrize("distro", ["debian", "other"])
def test_own_install_script(checkout: Path, distro: str) -> None:
    """A config can replace the scripts of ci-containers, and add some."""
    script = Path(f"containerdisks/{distro}.sh")
    (checkout / "containerdisks").mkdir()
    (checkout / script).touch()
    images = {img.name: img for img in load_config(Path()).images}
    assert build.install_script(images[f"disk-{distro}"]) == script


@pytest.mark.parametrize(
    ("name", "missing"),
    [
        ("own", "templates/Dockerfile.other.j2"),
        ("disk-other", "containerdisks/other.sh"),
    ],
)
@pytest.mark.usefixtures("checkout")
def test_missing_file(
    capsys: pytest.CaptureFixture[str], name: str, missing: str
) -> None:
    assert cli.main(["prepare", "--name", name]) == 1
    assert capsys.readouterr().err == f"error: image '{name}': {missing} is missing\n"


def render_own(checkout: Path, distro: str, name: str, template: str) -> list[str]:
    """The Dockerfile of an image, with a template in the config."""
    path = checkout / f"templates/Dockerfile.{distro}.j2"
    path.write_text(template, encoding="utf-8")
    assert cli.main(["generate", "--name", name]) == 0
    text = (checkout / f"build/{name}/Dockerfile").read_text(encoding="utf-8")
    return text.splitlines()


@pytest.mark.parametrize(
    ("distro", "name"), [("debian", "proj-debian"), ("other", "own")]
)
def test_own_template(checkout: Path, distro: str, name: str) -> None:
    """A config can replace the templates of ci-containers, and add some."""
    lines = render_own(checkout, distro, name, "FROM {{ image.base_image }}\n# own")
    assert lines[1:] == ["# own"]


def test_extended_template(checkout: Path) -> None:
    """A template can extend the one it replaces."""
    default = build.render(load_config(Path()).images[0]).splitlines()
    lines = render_own(
        checkout,
        "debian",
        "proj-debian",
        '{% extends "ci-containers/Dockerfile.debian.j2" %}\n'
        "{% block env %}\n{{ super() }}\nENV A=b\n{% endblock %}\n"
        "{% block extra %}\nRUN {{ image.name }}\n{% endblock %}\n",
    )
    added = ["ENV A=b", "RUN proj-debian"]
    assert [line for line in lines if line in added] == added
    assert [line for line in lines if line and line not in added] == [
        line for line in default if line
    ]


@pytest.mark.parametrize("path", sorted(build.TEMPLATE_DIR.glob("Dockerfile.*")))
def test_blocks(path: Path) -> None:
    """All templates can be extended in the same way."""
    if path.name != "Dockerfile.containerdisk.j2":
        blocks = re.findall(r"{% block (\w+) %}", path.read_text(encoding="utf-8"))
        assert blocks == ["env", "install", "extra"]


def test_own_labels(checkout: Path) -> None:
    """A config can replace the templates of ci-containers."""
    (checkout / "templates/labels.j2").write_text("LABEL a=b", encoding="utf-8")
    assert cli.main(["generate", "--name", "proj-debian"]) == 0
    text = (checkout / "build/proj-debian/Dockerfile").read_text(encoding="utf-8")
    assert text.endswith("LABEL a=b")


def test_tool_no_image(docker: Path) -> None:
    assert cli.main(["tool", "--no-image", "t", "debian"]) == 0
    assert calls(docker) == ["create", "cp", "start", "cp", "cp", "rm"]


def test_tool_of_two_projects(docker: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = Path("projects/proj.yaml").read_text(encoding="utf-8")
    text = text.replace("proj-", "x-").replace("disk-", "y-")
    text = text.replace("name: tooled", "name: z").replace("name: own", "name: o")
    Path("projects/other.yaml").write_text(text, encoding="utf-8")
    assert cli.main(["tool", "--no-image", "t", "debian"]) == 1
    assert "use --project" in capsys.readouterr().err
    args = ["tool", "--no-image", "--project", "other", "t", "debian"]
    assert cli.main(args) == 0
    assert "ci:other-t-debian-staging" in docker.read_text(encoding="utf-8")


def test_failed_tool(docker: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The exit code is that of Docker, and the container is removed."""
    monkeypatch.setenv("FAIL", "start")
    assert cli.main(["tool", "--no-image", "t", "debian"]) == 3
    assert calls(docker) == ["create", "cp", "start", "rm"]


def test_docker_missing(docker: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["build", "--docker", "no-such-cmd", "--name", "proj-fedora"]) == 1
    assert "no-such-cmd" in capsys.readouterr().err


def test_other_directory(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The files are created in the current directory, not next to the config."""
    monkeypatch.chdir(tmp_path)
    for option in ["--config", str(checkout)], ["--config=config"]:
        assert cli.main([*option, "generate", "--name", "proj-debian"]) == 0
        assert (tmp_path / "build/proj-debian/Dockerfile").is_file()
    assert not (checkout / "build").exists()


def test_missing_config(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--config", "nope", "list"]) == 1
    assert capsys.readouterr().err.startswith("error: nope: has no distros.yaml")


@pytest.mark.parametrize("args", [["--help"], ["build", "-h"]])
def test_help_without_config(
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
