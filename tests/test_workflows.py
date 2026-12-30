# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""The job matrices of the workflows."""

import pytest

from ci_containers.config import Config
from ci_containers.workflows import build_matrix, cleanup_matrix

from .conftest import LoadProject, image, tool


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
        "staging": ["t-debian-staging"],
        "images": ["plain"],
        "images_with_tools": ["tooled"],
        "containerdisks": ["disk", "vm"],
    }
    assert matrix["tools"]["include"] == [
        {"tool": "t", "distro": "debian", "staging": "t-debian-staging"}
    ]


def test_staging_is_not_published(config: Config) -> None:
    (job,) = build_matrix(config, "1.0")["staging"]["include"]
    assert "tags" not in job


def test_guestfs_only_to_install_packages(config: Config) -> None:
    disk, vm = build_matrix(config)["containerdisks"]["include"]
    assert disk["guestfs"]
    assert not vm["guestfs"]


@pytest.mark.parametrize(
    ("version", "tags"), [("", ["next"]), ("1.2", ["next", "1.2", "latest"])]
)
def test_tags(config: Config, version: str, tags: list[str]) -> None:
    (job,) = build_matrix(config, version)["images"]["include"]
    assert job["tags"].split("\n") == [f"ghcr.io/owner/plain:{t}" for t in tags]


def test_cleanup(config: Config) -> None:
    """The tags which move are kept, staging images aren't in the registry."""
    assert cleanup_matrix(config) == {
        "include": [
            {
                "project": "proj",
                "account": "owner",
                "image_names": "plain tooled disk vm",
                "image_tags": "!next !latest",
                "cut_off": "1w",
            }
        ]
    }
