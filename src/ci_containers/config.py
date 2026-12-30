# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""Load and check the config: the distros, bundles, projects and images."""

import os
import re
import subprocess
from collections import Counter
from collections.abc import Hashable, Iterable, Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from .errors import Error

CONFIG_DIR = Path("config")
BUILD_DIR = Path("build")

# Version of the format of the project config. Optional keys can be added,
# everything else needs a new version.
FORMAT_VERSION = 1


class Kind(StrEnum):
    """The kinds of images."""

    CONTAINER = "container"
    CROSS = "cross"
    CONTAINERDISK = "containerdisk"


# The keys allowed in the config, for an image also those of each kind.
COMMON_KEYS = {"distros", "bundles"}
PROJECT_KEYS = {"version", "images", "bundles", "tools", "registry", "labels"}
REGISTRY_KEYS = {"url", "tags", "release_tags", "cleanup_after"}
TOOL_KEYS = {"bundles", "script", "binaries"}
IMAGE_KEYS = {"name", "kind", "description", "bundles", "distros"}
KIND_KEYS: dict[Kind, set[str]] = {
    Kind.CONTAINER: {"tools"},
    Kind.CROSS: {"arches", "foreign_packages"},
    Kind.CONTAINERDISK: set(),
}

# The packages of each bundle: name -> distro -> packages.
type Bundles = dict[str, dict[str, list[str]]]


@dataclass(frozen=True, kw_only=True)
class Registry:
    """Where the images of a project are published, and for how long."""

    url: str
    tags: list[str] = field(default_factory=lambda: ["next"])
    release_tags: list[str] = field(default_factory=lambda: ["{version}", "latest"])
    cleanup_after: str = "1w"


@dataclass(frozen=True, kw_only=True)
class Tool:
    """A tool which is built from source and copied into images."""

    name: str
    bundles: list[str]
    script: Path
    binaries: list[str]

    def staging_name(self, distro: str) -> str:
        """Name of the image the tool is built in."""
        return f"{self.name}-{distro}-staging"


@dataclass(frozen=True, kw_only=True)
class Project:
    """The settings of a project."""

    name: str
    registry: Registry
    labels: dict[str, str]
    tools: dict[str, Tool]


@dataclass(frozen=True, kw_only=True)
class Image:
    """One image to build, everything from the config resolved."""

    project: Project
    kind: Kind
    distro: str
    name: str
    description: str
    packages: list[str]
    base_image: str = ""
    arch: str = ""
    cross: dict[str, Any] = field(default_factory=dict)
    vm_image: dict[str, str] = field(default_factory=dict)
    # The partition of a containerDisk to enlarge, and by how much.
    grow: dict[str, str] = field(default_factory=dict)
    tools: list[Tool] = field(default_factory=list)
    # The image for building a tool, it isn't published.
    staging: bool = False

    @property
    def build_dir(self) -> Path:
        return BUILD_DIR / self.name

    @property
    def dockerfile(self) -> Path:
        return self.build_dir / "Dockerfile"

    @property
    def context(self) -> Path:
        return self.build_dir if self.kind is Kind.CONTAINERDISK else Path()

    @property
    def local_tag(self) -> str:
        return f"ci:{self.name.replace('.', '-')}"

    @property
    def url(self) -> str:
        """The image in the registry, without a tag."""
        return f"{self.project.registry.url}/{self.name}"

    @property
    def disk(self) -> str:
        """File name of the VM disk of a containerDisk."""
        return f"{self.distro}-{self.project.name}.qcow2"

    @property
    def vm_image_url(self) -> str:
        """Where to download the released VM image."""
        return self.vm_image["url"].format(**self.vm_image)

    @property
    def binaries(self) -> list[str]:
        """The binaries of all tools of the image."""
        return [binary for tool in self.tools for binary in tool.binaries]


@dataclass(frozen=True, kw_only=True)
class Config:
    """The whole config."""

    distros: dict[str, Any]
    projects: dict[str, Project]
    images: list[Image]

    def staging_images(self, image: Image) -> Iterator[tuple[Tool, Image]]:
        """The tools of an image and the images to build them in."""
        for tool in image.tools:
            name = tool.staging_name(image.distro)
            yield tool, next(i for i in self.images if i.name == name)


class Loader(yaml.SafeLoader):
    """SafeLoader which rejects duplicate keys instead of using the last one."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Hashable, Any]:
        keys = Counter(self.construct_object(k, deep=True) for k, _ in node.value)
        for key, count in keys.items():
            if count > 1:
                raise Error(f"{node.start_mark.name}: duplicate key '{key}'")
        return super().construct_mapping(node, deep)


def load_files(
    files: Iterable[Path], allowed: set[str], version: int | None = None
) -> dict[str, Any]:
    """Load and merge YAML files. Lists are joined, keys must be unique."""
    merged: dict[str, Any] = {}
    for path in files:
        with path.open(encoding="utf-8") as f:
            data = yaml.load(f, Loader) or {}
        if version is not None and data.pop("version", None) != version:
            raise Error(f"{path}: needs 'version: {version}'")
        for key, value in data.items():
            if key not in allowed:
                raise Error(f"{path}: unknown key '{key}'")
            if key not in merged:
                merged[key] = value
            elif isinstance(value, list):
                merged[key] = merged[key] + value
            else:
                for name in value:
                    if name in merged[key]:
                        raise Error(f"{path}: '{name}' already defined in {key}")
                merged[key] = merged[key] | value
    return merged


def github_repository() -> str:
    """The GitHub repository, <owner>/<name>."""
    if repository := os.environ.get("GITHUB_REPOSITORY"):
        return repository
    try:
        remote = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            text=True,
            capture_output=True,
            check=False,
        ).stdout.strip()
    except FileNotFoundError:
        remote = ""
    match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(\.git)?/?$", remote)
    if not match:
        raise Error(
            "can't tell the GitHub repository from the git remote 'origin', "
            "set GITHUB_REPOSITORY=<owner>/<name>"
        )
    return match[1]


def load_config(directory: Path) -> Config:
    """Load the config from a directory and check it."""
    common = load_files(sorted(directory.glob("*.yaml")), COMMON_KEYS)
    distros = common["distros"]
    repository = github_repository()
    projects: dict[str, Project] = {}
    images: list[Image] = []

    # A project is either a file or a directory with files.
    for path in sorted((directory / "projects").iterdir()):
        name = path.stem
        if name in projects:
            raise Error(f"{name}: both a file and a directory")
        files = sorted(path.glob("*.yaml")) if path.is_dir() else [path]
        data = load_files(files, PROJECT_KEYS, FORMAT_VERSION)
        projects[name] = _load_project(name, data, repository)
        images += _ImageLoader(projects[name], data, distros, common["bundles"]).load()

    _check_images(images)
    return Config(distros=distros, projects=projects, images=images)


def _load_project(name: str, data: dict[str, Any], repository: str) -> Project:
    registry = data.get("registry", {})
    for key in registry:
        if key not in REGISTRY_KEYS:
            raise Error(f"{name}: unknown key '{key}' in registry")

    tools = {}
    for tool, spec in data.get("tools", {}).items():
        if set(spec) != TOOL_KEYS:
            keys = ", ".join(sorted(TOOL_KEYS))
            raise Error(f"{name}: tool '{tool}' needs the keys {keys}")
        tools[tool] = Tool(
            name=tool,
            bundles=spec["bundles"],
            script=Path(spec["script"]),
            binaries=spec["binaries"],
        )

    # The defaults come from the GitHub repository.
    owner = repository.split("/")[0]
    source = f"https://github.com/{repository}"
    labels = {
        "org.opencontainers.image.source": source,
        "org.opencontainers.image.url": source,
        "org.opencontainers.image.vendor": owner,
    }
    return Project(
        name=name,
        registry=Registry(**{"url": f"ghcr.io/{owner.lower()}"} | registry),
        labels=labels | data.get("labels", {}),
        tools=tools,
    )


class _ImageLoader:
    """Resolves the images of one project."""

    def __init__(
        self,
        project: Project,
        data: dict[str, Any],
        distros: dict[str, Any],
        common_bundles: Bundles,
    ) -> None:
        bundles: Bundles = data.get("bundles", {})
        for name in bundles:
            if name in common_bundles:
                raise Error(f"{project.name}: bundle '{name}' already defined")
        self.project = project
        self.specs: list[dict[str, Any]] = data.get("images", [])
        self.distros = distros
        self.bundles = common_bundles | bundles

    def load(self) -> list[Image]:
        """The images of the project, and those to build their tools in."""
        images = [image for spec in self.specs for image in self._images(spec)]
        staging = {
            tool.staging_name(image.distro): self._staging_image(tool, image.distro)
            for image in images
            for tool in image.tools
        }
        return images + list(staging.values())

    def _images(self, spec: dict[str, Any]) -> Iterator[Image]:
        where = f"{self.project.name}: image '{spec.get('name')}'"
        try:
            kind = Kind(spec.get("kind", Kind.CONTAINER))
        except ValueError:
            raise Error(f"{where}: unknown kind '{spec['kind']}'") from None
        for key in spec:
            if key not in IMAGE_KEYS | KIND_KEYS[kind]:
                raise Error(f"{where}: unknown key '{key}' for kind {kind}")
        required = ["name", "description", "distros"]
        if kind is Kind.CROSS:
            required.append("arches")
        for key in required:
            if key not in spec:
                raise Error(f"{where}: '{key}' is missing")

        for distro in spec["distros"]:
            if distro not in self.distros:
                raise Error(f"{where}: unknown distro '{distro}'")
            for arch in spec.get("arches", [""]):
                yield self._image(where, spec, kind, distro, arch)

    def _staging_image(self, tool: Tool, distro: str) -> Image:
        spec = {
            "name": tool.staging_name(distro),
            "description": f"Staging container to build {tool.name} ({distro})",
            "bundles": tool.bundles,
        }
        where = f"{self.project.name}: tool '{tool.name}'"
        return self._image(where, spec, Kind.CONTAINER, distro, staging=True)

    def _image(
        self,
        where: str,
        spec: dict[str, Any],
        kind: Kind,
        distro: str,
        arch: str = "",
        staging: bool = False,
    ) -> Image:
        base = self.distros[distro]
        packages = self._packages(where, spec.get("bundles", []), distro)

        cross: dict[str, Any] = {}
        if kind is Kind.CROSS:
            if arch not in base.get("cross", {}):
                raise Error(f"{where}: distro '{distro}' has no cross arch '{arch}'")
            cross = base["cross"][arch]
            packages += cross["packages"]
            packages += [
                f"{package}:{cross['dpkg_arch']}"
                for package in spec.get("foreign_packages", [])
            ]

        vm_image = base.get("vm_image", {}) if kind is Kind.CONTAINERDISK else {}
        if vm_image and packages:
            raise Error(
                f"{where}: can't install bundles into the VM image of '{distro}'"
            )

        # The cross containers are based on the regular container.
        base_key = Kind.CONTAINER if kind is Kind.CROSS else kind
        if not vm_image and base_key not in base:
            raise Error(f"{where}: distro '{distro}' has no '{base_key}' image")

        try:
            name = spec["name"].format(distro=distro, arch=arch)
            description = spec["description"].format(distro=distro, arch=arch)
        except KeyError as e:
            raise Error(f"{where}: unknown placeholder {e}") from None

        tools = []
        for tool in spec.get("tools", []):
            if tool not in self.project.tools:
                raise Error(f"{where}: unknown tool '{tool}'")
            tools.append(self.project.tools[tool])

        return Image(
            project=self.project,
            kind=kind,
            distro=distro,
            arch=arch,
            name=name,
            description=description,
            packages=packages,
            base_image=base.get(base_key, ""),
            cross=cross,
            vm_image=vm_image,
            grow=base.get("grow", {}) if kind is Kind.CONTAINERDISK else {},
            tools=tools,
            staging=staging,
        )

    def _packages(self, where: str, bundles: list[str], distro: str) -> list[str]:
        """The packages of the bundles, each only once."""
        packages: dict[str, None] = {}
        for bundle in bundles:
            if distro not in self.bundles.get(bundle, {}):
                raise Error(f"{where}: no bundle '{bundle}' for distro '{distro}'")
            packages |= dict.fromkeys(self.bundles[bundle][distro])
        return list(packages)


def _check_images(images: list[Image]) -> None:
    for name, count in Counter(image.name for image in images).items():
        if count > 1:
            raise Error(f"image '{name}' is defined more than once")
    for image in images:
        if len(set(image.binaries)) != len(image.binaries):
            raise Error(f"image '{image.name}': two tools have the same binary")
