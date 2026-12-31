# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""The job matrices of the workflows."""

from pathlib import Path

import pytest

from ci_containers.config import Config
from ci_containers.workflows import build_matrix, cleanup_matrix

from .conftest import LoadProject, image, tool, write_yaml


@pytest.fixture
def config(load_project: LoadProject) -> Config:
    return load_project(
        images=[
            image(name="plain"),
            image(name="tooled", tools=["t"]),
            image(name="disk", kind="containerdisk"),
            image(name="vm", kind="containerdisk", distros=["freebsd"]),
        ],
        tools={"t": tool()},
    )


def test_stages(config: Config) -> None:
    matrix = build_matrix(config)
    names = {
        stage: [job.get("name") for job in jobs["include"]]
        for stage, jobs in matrix.items()
        if stage != "tools"
    }
    assert names == {
        "staging": ["proj-t-debian-staging"],
        "images": ["plain"],
        "images_with_tools": ["tooled"],
        "containerdisks": ["disk", "vm"],
    }
    assert matrix["tools"]["include"] == [
        {
            "project": "proj",
            "tool": "t",
            "distro": "debian",
            "staging": "proj-t-debian-staging",
        }
    ]


def test_only_own_tools(config_dir: Path, load_project: LoadProject) -> None:
    """Two projects can have a tool with the same name."""
    spec = {
        "version": 1,
        "images": [image(name="other", tools=["t"])],
        "tools": {"t": tool()},
    }
    write_yaml(config_dir / "projects/other.yaml", spec)
    config = load_project(
        images=[image(name="tooled", tools=["t", "u"])],
        tools={"t": tool(), "u": tool(binaries=["u"])},
    )
    matrix = build_matrix(config)
    jobs = matrix["images_with_tools"]["include"]
    assert {job["name"]: job["tools"] for job in jobs} == {
        "other": "@(tool-other-t-debian-staging)",
        "tooled": "@(tool-proj-t-debian-staging|tool-proj-u-debian-staging)",
    }
    assert len(matrix["tools"]["include"]) == 3


def test_staging_is_not_published(config: Config) -> None:
    (job,) = build_matrix(config)["staging"]["include"]
    assert "tags" not in job


def test_guestfs_only_to_install_packages(config: Config) -> None:
    disk, vm = build_matrix(config)["containerdisks"]["include"]
    assert disk["guestfs"]
    assert not vm["guestfs"]


def test_tags(load_project: LoadProject) -> None:
    config = load_project(images=[image(name="a")], registry={"tags": ["next", "x"]})
    (job,) = build_matrix(config)["images"]["include"]
    assert job["tags"] == "ghcr.io/owner/repo/a:next\nghcr.io/owner/repo/a:x"


def test_cleanup_without_repository(load_project: LoadProject) -> None:
    config = load_project(images=[image(name="a")], registry={"url": "ghcr.io/me"})
    (job,) = cleanup_matrix(config)["include"]
    assert (job["account"], job["image_names"]) == ("me", "a")


def test_cleanup(config: Config) -> None:
    """Releases are kept, and staging images aren't in the registry."""
    assert cleanup_matrix(config) == {
        "include": [
            {
                "project": "proj",
                "account": "owner",
                "image_names": "repo/plain repo/tooled repo/disk repo/vm",
                "image_tags": "!next !v* !latest",
                "cut_off": "1w",
            }
        ]
    }
