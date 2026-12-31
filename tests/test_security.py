# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""Rules for the workflows, as other repositories run them with their permissions."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from ci_containers.config import ROOT

FILES = sorted((ROOT / ".github").glob("workflows/*.yml"))
ACTIONS = sorted((ROOT / ".github").glob("actions/*/action.yml"))


def steps(path: Path) -> Iterator[dict[str, Any]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for job in data.get("jobs", {"": data.get("runs")}).values():
        yield from job.get("steps", [])


@pytest.mark.parametrize(
    "path", FILES + ACTIONS, ids=lambda path: str(path.parent.name)
)
def test_steps(path: Path) -> None:
    for step in steps(path):
        # A value in a script is code. The packages to install are set by us.
        script = step.get("run", "").replace("${{ inputs.packages }}", "")
        assert "${{" not in script, step["name"]
        # A tag can be moved to another commit.
        uses = step.get("uses", "./")
        assert uses.startswith("./") or re.search(r"@[0-9a-f]{40}$", uses)


@pytest.mark.parametrize(
    "path", FILES + ACTIONS, ids=lambda path: str(path.parent.name)
)
def test_no_cache(path: Path) -> None:
    """Any job of a build can write to the cache, so none may use what is in it."""
    for step in steps(path):
        action = step.get("uses", "").partition("@")[0]
        assert action not in ("actions/cache", "docker/setup-qemu-action")
        if action == "docker/setup-buildx-action":
            assert step["with"]["cache-binary"] is False


@pytest.mark.parametrize("name", ["images", "release", "registry"])
def test_no_token_in_checkout(name: str) -> None:
    for step in steps(ROOT / f".github/workflows/{name}.yml"):
        if step.get("uses", "").startswith("actions/checkout@"):
            assert step["with"]["persist-credentials"] is False


@pytest.mark.parametrize(
    ("name", "jobs"),
    [("images", ["matrix", "staging", "tools"]), ("registry", ["config"])],
)
def test_read_only_jobs(name: str, jobs: list[str]) -> None:
    """Jobs which don't publish can't, whatever the caller allows."""
    path = ROOT / f".github/workflows/{name}.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for job in jobs:
        assert data["jobs"][job]["permissions"] == {"contents": "read"}
