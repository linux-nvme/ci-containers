# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""A small config for the tests, and a stand-in for Docker."""

import os
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

from ci_containers.config import Config, load_config

DISTROS: dict[str, Any] = {
    "debian": {"container": "debian:13", "containerdisk": "disks/debian:13"},
    "fedora": {"container": "fedora:45"},
    "tumbleweed": {
        "containerdisk": "disks/tumbleweed:1",
        "grow": {"partition": "/dev/sda3", "size": "2G"},
    },
    "freebsd": {
        "vm_image": {
            "version": "15",
            "url": "https://example.org/{version}.xz",
            "sha512": "abc",
        }
    },
    "ubuntu": {
        "container": "ubuntu:noble",
        "cross": {
            "ppc64le": {
                "dpkg_arch": "ppc64el",
                "apt_repo": "http://example.org/",
                "packages": ["gcc-ppc64le"],
            }
        },
    },
}
BUNDLES: dict[str, Any] = {
    "base": {
        "debian": ["git", "make"],
        "fedora": ["git"],
        "tumbleweed": ["git"],
        "ubuntu": ["git"],
    },
    "extra": {"debian": ["make", "jq"]},
}

# Enough to tell what is rendered, the real ones are in the examples.
TEMPLATE = """\
FROM {{ image.base_image }}
RUN install {{ image.packages | join(" ") }}
{% include "labels.j2" %}
"""

type LoadProject = Callable[..., Config]


# Don't depend on the git remote or the settings of the developer.
os.environ["GITHUB_REPOSITORY"] = "Owner/repo"
os.environ.pop("DOCKER", None)


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    """A config without projects."""
    directory = tmp_path / "config"
    (directory / "projects").mkdir(parents=True)
    (directory / "t.sh").touch()
    (directory / "templates").mkdir()
    for name in "debian", "fedora":
        path = directory / f"templates/Dockerfile.{name}.j2"
        path.write_text(TEMPLATE, encoding="utf-8")
    (directory / "containerdisks").mkdir()
    for name in "debian", "tumbleweed":
        (directory / f"containerdisks/{name}.sh").touch()
    write_yaml(directory / "distros.yaml", {"version": 1, "distros": DISTROS})
    write_yaml(directory / "bundles.yaml", {"version": 1, "bundles": BUNDLES})
    return directory


@pytest.fixture
def load_project(config_dir: Path) -> LoadProject:
    """Load the config with a project "proj", made from the arguments."""

    def load(**project: Any) -> Config:
        write_yaml(config_dir / "projects/proj.yaml", {"version": 1} | project)
        return load_config(config_dir)

    return load


def write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.write_text(yaml.safe_dump(data), encoding="utf-8")


def image(**keys: Any) -> dict[str, Any]:
    """An image for the config, with defaults for the required keys."""
    defaults = {"name": "proj-{distro}", "description": "d", "distros": ["debian"]}
    return deepcopy(defaults) | keys


def tool(**keys: Any) -> dict[str, Any]:
    """A tool for the config."""
    defaults = {"bundles": ["base"], "script": "../t.sh", "binaries": ["t"]}
    return deepcopy(defaults) | keys
