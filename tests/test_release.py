# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""Releasing the published images, with a stand-in for Docker."""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from ci_containers import release
from ci_containers.config import Config
from ci_containers.errors import Error

from .conftest import LoadProject, image, tool

REVISION = "c0ffee"
TOOL = "tool/repo"


@pytest.fixture
def config(load_project: LoadProject) -> Config:
    return load_project(
        images=[image(name="a", tools=["t"]), image(name="b")], tools={"t": tool()}
    )


@pytest.fixture(autouse=True)
def gh(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A stand-in for gh, which logs its arguments and fails for the digest $BAD."""
    directory = tmp_path / "gh"
    directory.mkdir()
    log = directory / "log"
    script = directory / "gh"
    script.write_text(
        f'#!/bin/sh\necho "$*" >> "{log}"\n'
        'case "$3" in *"@${BAD:-none}") exit 1 ;; esac\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(directory), prepend=os.pathsep)
    return log


class Registry:
    """The images in the registry, and the calls of Docker."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.log = directory / "log"
        self.log.touch()
        self.docker = str(directory / "docker")
        # inspect gets the name as the 4th argument.
        script = f"""#!/bin/sh
if [ "$3" = inspect ]; then
    cat "{directory}/$(echo "$4" | tr / _).json"
else
    echo "$*" >> "{self.log}"
fi
"""
        Path(self.docker).write_text(script, encoding="utf-8")
        Path(self.docker).chmod(0o755)

    def add(self, name: str, digest: str, labels: dict[str, str] | None) -> None:
        info: dict[str, Any] = {
            "manifest": {"digest": digest},
            "image": {"config": {"Labels": labels}},
        }
        path = self.directory / f"{name.replace('/', '_')}.json"
        path.write_text(json.dumps(info), encoding="utf-8")

    def calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines()


@pytest.fixture
def registry(tmp_path: Path) -> Registry:
    directory = tmp_path / "registry"
    directory.mkdir()
    registry = Registry(directory)
    for name in "a", "b":
        labels = {release.REVISION_LABEL: REVISION}
        registry.add(f"ghcr.io/owner/repo/{name}:next", f"sha256:{name}", labels)
    return registry


def test_release(config: Config, registry: Registry) -> None:
    """The images are tagged by digest, the staging image isn't released."""
    candidates = release.find_candidates(config, REVISION, TOOL, registry.docker)
    release.publish(candidates, "v1.2", registry.docker, dry_run=False)
    assert registry.calls() == [
        "buildx imagetools create --prefer-index=false "
        f"--tag=ghcr.io/owner/repo/{name}:v1.2 --tag=ghcr.io/owner/repo/{name}:latest "
        f"ghcr.io/owner/repo/{name}@sha256:{name}"
        for name in ("a", "b")
    ]
    notes = release.notes(candidates, "tool/repo@0123456789abcdef")
    assert "| `ghcr.io/owner/repo/a` | `sha256:a` |" in notes
    assert "at [0123456789ab](https://github.com/tool/repo/commit/0123456789ab" in notes


def test_dry_run(config: Config, registry: Registry) -> None:
    candidates = release.find_candidates(config, REVISION, TOOL, registry.docker)
    release.publish(candidates, "v1.2", registry.docker, dry_run=True)
    assert len(registry.calls()) == 2
    assert all("--dry-run" in call for call in registry.calls())


def test_all_problems_are_reported(config: Config, registry: Registry) -> None:
    registry.add("ghcr.io/owner/repo/a:next", "sha256:a", None)
    registry.add(
        "ghcr.io/owner/repo/b:next", "sha256:b", {release.REVISION_LABEL: "badcafe"}
    )
    with pytest.raises(Error) as error:
        release.find_candidates(config, REVISION, TOOL, registry.docker)
    assert "a:next: built from an unknown commit" in str(error.value)
    assert "b:next: built from badcafe, not from c0ffee" in str(error.value)


def test_attestation(config: Config, registry: Registry, gh: Path) -> None:
    release.find_candidates(config, REVISION, TOOL, registry.docker)
    calls = gh.read_text(encoding="utf-8").splitlines()
    assert calls == [
        f"attestation verify oci://ghcr.io/owner/repo/{name}@sha256:{name} "
        f"--predicate-type={predicate} --repo=Owner/repo "
        "--signer-workflow=tool/repo/.github/workflows/images.yml "
        "--source-ref=refs/heads/main --source-digest=c0ffee"
        for name in ("a", "b")
        for predicate in (release.PROVENANCE, release.SBOM)
    ]


def test_vm_disk_has_no_sbom(
    load_project: LoadProject, registry: Registry, gh: Path
) -> None:
    config = load_project(images=[image(name="a", kind="containerdisk")])
    release.find_candidates(config, REVISION, TOOL, registry.docker)
    assert release.SBOM not in gh.read_text(encoding="utf-8")


def test_invalid_attestation(
    config: Config, registry: Registry, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BAD", "sha256:b")
    with pytest.raises(Error, match=r"b:next: no valid attestation .* for sha256:b"):
        release.find_candidates(config, REVISION, TOOL, registry.docker)


def test_missing_image(load_project: LoadProject, registry: Registry) -> None:
    config = load_project(images=[image(name="c")])
    with pytest.raises(Error, match="c:next: not found"):
        release.find_candidates(config, REVISION, TOOL, registry.docker)


@pytest.mark.parametrize("version", ["1.41", "v1", "v1.41-rc1", "latest", "v1.41 "])
def test_invalid_version(version: str) -> None:
    with pytest.raises(Error, match="isn't a version"):
        release.check_version(version)


def test_valid_version() -> None:
    release.check_version("v1.41")
    release.check_version("v1.41.1")
