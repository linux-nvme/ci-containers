# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""Loading and checking the config."""

import subprocess
from pathlib import Path
from typing import Any

import pytest

from ci_containers.config import Kind, github_repository, load_config
from ci_containers.errors import Error

from .conftest import LoadProject, image, tool, write_yaml


def test_container(load_project: LoadProject) -> None:
    config = load_project(images=[image(bundles=["base", "extra"])])
    (img,) = config.images
    assert img.name == "proj-debian"
    assert img.kind is Kind.CONTAINER
    assert img.base_image == "debian:13"
    # "make" is in both bundles.
    assert img.packages == ["git", "make", "jq"]
    assert img.context == Path()
    assert img.dockerfile == Path("build/proj-debian/Dockerfile")


def test_family(load_project: LoadProject) -> None:
    """A version has the packages of its family, or its own instead."""
    config = load_project(
        images=[image(distros=["debian", "debian-12"], bundles=["base", "own"])],
        bundles={"own": {"debian": ["new"], "debian-12": ["old"]}},
    )
    new, old = config.images
    assert (new.name, old.name) == ("proj-debian", "proj-debian-12")
    assert (new.base_image, old.base_image) == ("debian:13", "debian:12")
    assert (new.family, old.family) == ("debian", "debian")
    assert new.packages == ["git", "make", "new"]
    assert old.packages == ["git", "make", "old"]


def test_family_is_only_a_name(config_dir: Path, load_project: LoadProject) -> None:
    """All versions can have one in their name, and it works for derived distros."""
    distros = {
        name: {"family": "debian", "container": "x"} for name in ("debian-13", "mint")
    }
    write_yaml(config_dir / "distros.yaml", {"version": 1, "distros": distros})
    config = load_project(images=[image(distros=list(distros), bundles=["base"])])
    assert [img.packages for img in config.images] == [["git", "make"]] * 2


def test_cross(load_project: LoadProject) -> None:
    spec = image(
        name="{distro}-{arch}",
        kind="cross",
        bundles=["base"],
        foreign_packages=["libc-dev"],
        distros=["ubuntu"],
        arches=["ppc64le"],
    )
    (img,) = load_project(images=[spec]).images
    assert img.name == "ubuntu-ppc64le"
    assert img.base_image == "ubuntu:noble"
    assert img.packages == ["git", "gcc-ppc64le", "libc-dev:ppc64el"]


@pytest.mark.parametrize(
    ("package", "expected"),
    [
        ("foo=1.2", "foo:ppc64el=1.2"),
        ("foo=1:2.0", "foo:ppc64el=1:2.0"),
        ("foo/noble-updates", "foo:ppc64el/noble-updates"),
    ],
)
def test_foreign_package_version(
    load_project: LoadProject, package: str, expected: str
) -> None:
    spec = image(
        kind="cross",
        foreign_packages=[package],
        distros=["ubuntu"],
        arches=["ppc64le"],
    )
    assert load_project(images=[spec]).images[0].packages[-1] == expected


def test_containerdisk(load_project: LoadProject) -> None:
    spec = image(kind="containerdisk", bundles=["base"])
    (img,) = load_project(images=[spec]).images
    assert img.base_image == "disks/debian:13"
    assert img.disk == "debian-proj.qcow2"
    assert img.context == Path("build/proj-debian")


def test_vm_image(load_project: LoadProject) -> None:
    spec = image(kind="containerdisk", distros=["freebsd"])
    (img,) = load_project(images=[spec]).images
    assert img.packages == []
    assert img.vm_image_url == "https://example.org/15.xz"


def test_local_tag_has_no_dot(load_project: LoadProject) -> None:
    (img,) = load_project(images=[image(name="a.b")]).images
    assert img.local_tag == "ci:a-b"


def test_staging_image_is_shared(load_project: LoadProject) -> None:
    config = load_project(
        images=[image(name="one", tools=["t"]), image(name="two", tools=["t"])],
        tools={"t": tool(bundles=["extra"])},
    )
    assert [i.name for i in config.images] == ["one", "two", "proj-t-debian-staging"]
    one, two, staging = config.images
    assert staging.staging
    assert staging.packages == ["make", "jq"]
    assert one.binaries == ["t"]
    for img in one, two:
        assert [i for _, i in config.staging_images(img)] == [staging]


def test_project_defaults(load_project: LoadProject) -> None:
    project = load_project().projects["proj"]
    assert project.cleanup_after == "1w"
    assert project.labels["org.opencontainers.image.vendor"] == "Owner"
    assert (
        project.labels["org.opencontainers.image.source"]
        == "https://github.com/Owner/repo"
    )


def test_project_overrides(load_project: LoadProject) -> None:
    config = load_project(
        registry={"cleanup_after": "10d"},
        labels={"org.opencontainers.image.vendor": "Me", "extra": "x"},
        images=[image()],
    )
    project = config.projects["proj"]
    assert config.images[0].url == "ghcr.io/owner/repo/proj-debian"
    assert project.cleanup_after == "10d"
    assert project.labels["org.opencontainers.image.vendor"] == "Me"
    assert project.labels["extra"] == "x"


def test_project_directory(config_dir: Path) -> None:
    """The files of a directory are merged."""
    directory = config_dir / "projects/proj"
    directory.mkdir()
    write_yaml(directory / "a.yaml", {"version": 1, "images": [image(name="a")]})
    write_yaml(
        directory / "b.yaml",
        {
            "version": 1,
            "images": [image(name="b", bundles=["own"])],
            "bundles": {"own": {"debian": ["vim"]}},
        },
    )
    config = load_config(config_dir)
    assert [i.name for i in config.images] == ["a", "b"]
    assert config.images[1].packages == ["vim"]


@pytest.mark.parametrize(
    ("project", "message"),
    [
        ({"version": 2}, "needs 'version: 1'"),
        ({"imags": []}, "unknown key 'imags'"),
        ({"registry": {"uri": "x"}}, "registry: unknown key 'uri'"),
        ({"bundles": {"base": {}}}, "bundle 'base' already defined"),
        ({"tools": {"t": {"script": "x"}}}, "tools, t: 'bundles' is missing"),
        ({"images": [image(kind="vm")]}, "unknown kind 'vm'"),
        ({"images": [image(arches=["x"])]}, "unknown key 'arches' for kind container"),
        ({"images": [{"name": "x"}]}, "'description' is missing"),
        ({"images": [image(kind="cross")]}, "'arches' is missing"),
        ({"images": [image(distros=["arch"])]}, "unknown distro 'arch'"),
        ({"images": [image(bundles=["nope"])]}, "no bundle 'nope'"),
        (
            {"images": [image(bundles=["extra"], distros=["fedora"])]},
            "no bundle 'extra' for distro 'fedora'",
        ),
        (
            {"images": [image(bundles=["x"], distros=["debian-12"])]},
            "no bundle 'x' for distro 'debian-12' or its family 'debian'",
        ),
        (
            {"images": [image(kind="cross", arches=["ppc64le"])]},
            "has no cross arch 'ppc64le'",
        ),
        (
            {"images": [image(kind="containerdisk", distros=["fedora"])]},
            "has no 'containerdisk' image",
        ),
        ({"images": [image(distros=["freebsd"])]}, "has no 'container' image"),
        ({"images": [image(name="{foo}")]}, "unknown placeholder 'foo'"),
        ({"images": [image(name="{")]}, "invalid placeholder in '{'"),
        ({"images": None}, "images: has to be a list, but is empty"),
        (
            {"images": [image(), image(distros="debian")]},
            "images, entry 2, distros: has to be a list, but is 'debian'",
        ),
        ({"images": [image(name=["x"])]}, "name: has to be a string, but is a list"),
        ({"labels": ["x"]}, "labels: has to be a mapping, but is a list"),
        ({"labels": {"a": 1.0}}, "labels, a: has to be a string, put quotes"),
        ({"labels": {True: "x"}}, "key True: has to be a string, put quotes"),
        ({"images": [image(tools=["t"])]}, "unknown tool 't'"),
        ({"version": True}, "needs 'version: 1'"),
        ({"images": [image(name="A b")]}, "image name: has to be a name with only"),
        ({"images": [image(description="a\nb")]}, "description: has to be a single"),
        ({"labels": {"a": "x\ny"}}, "labels, a: has to be a single line"),
        ({"labels": {"a b": "x"}}, "key a b: has to be the name of a label"),
        ({"bundles": {"b": {"debian": ["make bash"]}}}, "has to be one package"),
        ({"bundles": {"b": {"debian": ["--force"]}}}, "has to be one package"),
        ({"bundles": {"b": {"debian": [""]}}}, "has to be one package"),
        # Look like "gcc": with an invisible character, and with a Cyrillic "c".
        ({"bundles": {"b": {"debian": ["gcc\u200b"]}}}, "has to be one package"),
        ({"bundles": {"b": {"debian": ["g\u0441c"]}}}, "has to be one package"),
        ({"images": [image(description="a\u202eb")]}, "of printable characters"),
        ({"tools": {"T": tool()}}, "tools, key T: has to be a name"),
        ({"tools": {"t": tool(binaries=["../t"])}}, "has to be a file name"),
        ({"registry": {"cleanup_after": "one week"}}, "has to be a number of days"),
        ({"images": [image(), image()]}, "'proj-debian' is defined more than once"),
        (
            {
                "images": [image(tools=["t", "u"])],
                "tools": {"t": tool(), "u": tool()},
            },
            "two tools have the same binary",
        ),
    ],
)
def test_invalid_project(
    load_project: LoadProject, project: dict[str, Any], message: str
) -> None:
    with pytest.raises(Error, match=message):
        load_project(**project)


def test_vm_image_with_bundles(config_dir: Path, load_project: LoadProject) -> None:
    bundles = {"base": {"freebsd": ["git"]}}
    write_yaml(config_dir / "bundles.yaml", {"version": 1, "bundles": bundles})
    spec = image(kind="containerdisk", distros=["freebsd"], bundles=["base"])
    with pytest.raises(Error, match="can't install bundles into the VM image"):
        load_project(images=[spec])


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("version: 1\nimages: [\n", r"proj.yaml: invalid YAML: (.|\n)*line 3"),
        ("version: 1\nlabels: {{x}}\n", "invalid YAML"),
        ("- version: 1\n", "has to be a mapping"),
        ("", "needs 'version: 1'"),
    ],
)
def test_invalid_file(config_dir: Path, content: str, message: str) -> None:
    (config_dir / "projects/proj.yaml").write_text(content, encoding="utf-8")
    with pytest.raises(Error, match=message):
        load_config(config_dir)


def test_other_file(config_dir: Path) -> None:
    (config_dir / "projects/proj.yml").touch()
    with pytest.raises(Error, match="neither a directory nor a"):
        load_config(config_dir)


def test_missing_tool_script(load_project: LoadProject) -> None:
    with pytest.raises(Error, match=r"projects/nope\.sh is missing"):
        load_project(tools={"t": tool(script="nope.sh")})


@pytest.mark.parametrize("link", [False, True])
def test_script_outside(
    config_dir: Path, load_project: LoadProject, link: bool
) -> None:
    (config_dir.parent / "outside.sh").touch()
    script = "../../outside.sh"
    if link:
        (config_dir / "link.sh").symlink_to("../outside.sh")
        script = "../link.sh"
    with pytest.raises(Error, match="is outside of the config"):
        load_project(tools={"t": tool(script=script)})


def test_no_distros(config_dir: Path) -> None:
    (config_dir / "distros.yaml").unlink()
    with pytest.raises(Error, match=r"has no distros\.yaml"):
        load_config(config_dir)


def test_invalid_distro(config_dir: Path) -> None:
    distros = {"x": {"contaner": "x"}}
    write_yaml(config_dir / "distros.yaml", {"version": 1, "distros": distros})
    with pytest.raises(Error, match="distros, x: unknown key 'contaner'"):
        load_config(config_dir)


@pytest.mark.parametrize(
    ("distro", "message"),
    [
        ({"container": "x", "grow": {"partition": "/dev/a1", "size": "2G"}}, "needs a"),
        (
            {
                "containerdisk": "x",
                "vm_image": {"url": "https://x/", "sha512": "0" * 128},
            },
            "can't have both",
        ),
        (
            {"containerdisk": "x", "grow": {"partition": "/dev/a1", "size": "a lot"}},
            "size: has to be a size",
        ),
        ({"container": "x\nRUN evil"}, "has to be the name of an image"),
        ({"container": "--platform=x"}, "has to be the name of an image"),
        ({"vm_image": {"url": "http://x/", "sha512": "0" * 128}}, "URL with https"),
        ({"vm_image": {"url": "https://x/", "sha512": "0"}}, "a SHA-512 checksum"),
        (
            {
                "cross": {
                    "a": {"dpkg_arch": "a", "apt_repo": "http://$(id)", "packages": []}
                }
            },
            "a URL with http or https",
        ),
        (
            {"containerdisk": "x", "grow": {"partition": "a1", "size": "2G"}},
            "has to be a partition",
        ),
    ],
)
def test_distro_keys(config_dir: Path, distro: dict[str, Any], message: str) -> None:
    write_yaml(config_dir / "distros.yaml", {"version": 1, "distros": {"x": distro}})
    with pytest.raises(Error, match=f"distros, x.*{message}"):
        load_config(config_dir)


def test_project_name(config_dir: Path) -> None:
    (config_dir / "projects/My project").mkdir()
    with pytest.raises(Error, match="the name of the project: has to be a name"):
        load_config(config_dir)


def test_duplicate_key(config_dir: Path) -> None:
    path = config_dir / "projects/proj.yaml"
    path.write_text("version: 1\nlabels: {a: x, a: y}\n", encoding="utf-8")
    with pytest.raises(Error, match="duplicate key 'a'"):
        load_config(config_dir)


def test_distros_without_version(config_dir: Path) -> None:
    write_yaml(config_dir / "distros.yaml", {"distros": {}})
    with pytest.raises(Error, match=r"distros\.yaml: needs 'version: 1'"):
        load_config(config_dir)


def test_no_bundles_file(config_dir: Path, load_project: LoadProject) -> None:
    (config_dir / "bundles.yaml").unlink()
    config = load_project(
        images=[image(bundles=["own"])], bundles={"own": {"debian": ["git"]}}
    )
    assert config.images[0].packages == ["git"]


def test_key_in_two_files(config_dir: Path) -> None:
    directory = config_dir / "projects/proj"
    directory.mkdir()
    for name in "a", "b":
        data = {"version": 1, "bundles": {"base": {}}}
        write_yaml(directory / f"{name}.yaml", data)
    with pytest.raises(Error, match="'base' already defined in bundles"):
        load_config(config_dir)


def test_file_and_directory(config_dir: Path) -> None:
    (config_dir / "projects/proj").mkdir()
    write_yaml(config_dir / "projects/proj.yaml", {"version": 1})
    with pytest.raises(Error, match="both a file and a directory"):
        load_config(config_dir)


@pytest.mark.parametrize(
    "remote",
    [
        "git@github.com:me/tool.git",
        "https://github.com/me/tool",
        "https://github.com/me/tool.git",
    ],
)
def test_repository_from_remote(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, remote: str
) -> None:
    monkeypatch.delenv("GITHUB_REPOSITORY")
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    with pytest.raises(Error, match="set GITHUB_REPOSITORY"):
        github_repository()
    subprocess.run(["git", "remote", "add", "origin", remote], check=True)
    assert github_repository() == "me/tool"
