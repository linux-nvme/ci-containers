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
from .schema import Check, dict_of, list_of, matching, record, text

# The checkout of ci-containers.
ROOT = Path(__file__).resolve().parents[2]

# Relative to the current directory, like everything which is created.
BUILD_DIR = Path("build")

# Version of the format of the config files. Optional keys can be added,
# everything else needs a new version.
FORMAT_VERSION = 1

# The tag of each build. A release has its version and LATEST_TAG in addition.
BUILD_TAG = "next"
LATEST_TAG = "latest"


class Kind(StrEnum):
    """The kinds of images."""

    CONTAINER = "container"
    CROSS = "cross"
    CONTAINERDISK = "containerdisk"


# What the values may be. They end up in shell commands, Dockerfiles, file names
# and URLs, so none can have more than it needs. Characters which can't be seen in a
# review are never allowed. To allow more later is easy, to allow less breaks
# existing configs.
NAME = matching(
    r"[a-z0-9]+((\.|_{1,2}|-+)[a-z0-9]+)*",
    "a name with only a-z and 0-9, and . _ - between them",
)
PACKAGE = matching(r"[!-,.-~][!-~]*", "one package, in ASCII and without spaces")
IMAGE = matching(r"[A-Za-z0-9][A-Za-z0-9._:/@-]*", "the name of an image")
APT_REPO = matching(r"https?://[A-Za-z0-9._:/~%+-]+", "a URL with http or https")
VM_URL = matching(r"https://[A-Za-z0-9._:/~%+{}-]+", "a URL with https")
SHA512 = matching(r"[0-9a-f]{128}", "a SHA-512 checksum in hex")
VERSION = matching(r"[A-Za-z0-9][A-Za-z0-9._-]*", "a version")
BINARY = matching(r"[A-Za-z0-9_][A-Za-z0-9._+-]*", "a file name without a directory")
LABEL = matching(r"[A-Za-z0-9][A-Za-z0-9._/-]*", "the name of a label")
AGE = matching(r"[1-9][0-9]*[dw]", "a number of days or weeks, such as 10d or 2w")
SIZE = matching(r"[1-9][0-9]*[MGT]", "a size, such as 500M or 2G")
PARTITION = matching(r"/dev/[a-z0-9]+", "a partition, such as /dev/sda3")


def LINE(where: str, value: Any) -> None:
    """Text for people, e.g. without characters which change its direction."""
    text(where, value)
    if not value.isprintable():
        raise Error(f"{where}: has to be a single line of printable characters")


# What the config files may have. Whether e.g. a bundle exists is checked later,
# when all files are loaded.
BUNDLES = dict_of(dict_of(list_of(PACKAGE)))
DISTRO = record(
    required={},
    optional={
        "family": NAME,
        "container": IMAGE,
        "containerdisk": IMAGE,
        "grow": record({"partition": PARTITION, "size": SIZE}, {}),
        "vm_image": record({"url": VM_URL, "sha512": SHA512}, {"version": VERSION}),
        "cross": dict_of(
            record(
                {"dpkg_arch": NAME, "apt_repo": APT_REPO, "packages": list_of(PACKAGE)},
                {},
            ),
            NAME,
        ),
    },
)
DISTROS_FILE = record({"distros": dict_of(DISTRO, NAME)}, {})
BUNDLES_FILE = record({"bundles": BUNDLES}, {})
PROJECT_FILE = record(
    required={},
    optional={
        "images": list_of(
            record(
                required={
                    "name": text,
                    "description": LINE,
                    "distros": list_of(text),
                },
                optional={
                    "kind": text,
                    "bundles": list_of(text),
                    "tools": list_of(text),
                    "arches": list_of(text),
                    "foreign_packages": list_of(PACKAGE),
                },
            )
        ),
        "bundles": BUNDLES,
        "tools": dict_of(
            record(
                required={
                    "bundles": list_of(text),
                    "script": text,
                    "binaries": list_of(BINARY),
                },
                optional={},
            ),
            NAME,
        ),
        "registry": record({}, {"cleanup_after": AGE}),
        "labels": dict_of(LINE, LABEL),
    },
)
# The keys of an image which only one kind has.
KIND_KEYS = {
    "tools": Kind.CONTAINER,
    "arches": Kind.CROSS,
    "foreign_packages": Kind.CROSS,
}

# The packages of each bundle: name -> distro -> packages.
type Bundles = dict[str, dict[str, list[str]]]


@dataclass(frozen=True, kw_only=True)
class Tool:
    """A tool which is built from source and copied into images."""

    name: str
    project: str
    bundles: list[str]
    script: Path
    binaries: list[str]

    def staging_name(self, distro: str) -> str:
        """Name of the image the tool is built in."""
        return f"{self.project}-{self.name}-{distro}-staging"


@dataclass(frozen=True, kw_only=True)
class Project:
    """The settings of a project."""

    name: str
    # The directory with the config, it can have own templates.
    directory: Path
    # The GitHub repository with the config of the project.
    repository: str
    # Age of the builds to delete.
    cleanup_after: str
    labels: dict[str, str]
    tools: dict[str, Tool]


@dataclass(frozen=True, kw_only=True)
class Image:
    """One image to build, everything from the config resolved."""

    project: Project
    kind: Kind
    distro: str
    # The distro it is a version of, or itself.
    family: str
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
    def distro_names(self) -> list[str]:
        """Where to look for what belongs to the distro, the first one wins."""
        return list(dict.fromkeys([self.distro, self.family]))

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
        return f"ghcr.io/{self.project.repository.lower()}/{self.name}"

    @property
    def disk(self) -> str:
        """File name of the VM disk of a containerDisk."""
        return f"{self.distro}-{self.project.name}.qcow2"

    @property
    def vm_image_url(self) -> str:
        """Where to download the released VM image."""
        where = f"distro '{self.distro}': vm_image, url"
        return format_text(where, self.vm_image["url"], **self.vm_image)

    @property
    def has_sbom(self) -> bool:
        """Whether its packages can be listed, not possible inside a VM disk."""
        return self.kind is not Kind.CONTAINERDISK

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
        # First the parent, it rejects keys which can't be counted.
        mapping = super().construct_mapping(node, deep)
        keys = Counter(self.construct_object(key, deep=True) for key, _ in node.value)
        for key, count in keys.items():
            if count > 1:
                raise Error(f"{node.start_mark.name}: duplicate key '{key}'")
        return mapping


def load_files(
    files: Iterable[Path], check: Check, version: int | None = None
) -> dict[str, Any]:
    """Load and merge YAML files. Lists are joined, keys must be unique."""
    merged: dict[str, Any] = {}
    for path in files:
        with path.open(encoding="utf-8") as f:
            try:
                data = yaml.load(f, Loader)
            except yaml.YAMLError as e:
                raise Error(f"{path}: invalid YAML: {e}") from None
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise Error(f"{path}: has to be a mapping")
        found = data.pop("version", None)
        # In Python True is 1.
        if version is not None and (isinstance(found, bool) or found != version):
            raise Error(f"{path}: needs 'version: {version}'")
        check(str(path), data)
        for key, value in data.items():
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


def github_repository(directory: Path = Path()) -> str:
    """The GitHub repository of a directory, <owner>/<name>."""
    if repository := os.environ.get("GITHUB_REPOSITORY"):
        return repository
    try:
        remote = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=directory,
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


def is_config(directory: Path) -> bool:
    """Whether the directory has a config."""
    return (directory / "distros.yaml").is_file() and (directory / "projects").is_dir()


def load_config(directory: Path) -> Config:
    """Load the config from a directory and check it.

    distros.yaml and bundles.yaml are for all projects in the directory. The
    bundles are optional.
    """
    if not is_config(directory):
        raise Error(
            f"{directory}: has no distros.yaml and projects/, "
            "set the directory with --config"
        )
    distros_file = directory / "distros.yaml"
    distros = load_files([distros_file], DISTROS_FILE, FORMAT_VERSION)["distros"]
    for name, distro in distros.items():
        _check_distro(f"{distros_file}: distros, {name}", distro)
    bundles: Bundles = {}
    bundles_file = directory / "bundles.yaml"
    if bundles_file.is_file():
        bundles = load_files([bundles_file], BUNDLES_FILE, FORMAT_VERSION)["bundles"]
    repository = github_repository(directory)
    projects: dict[str, Project] = {}
    images: list[Image] = []

    # A project is either a file or a directory with files.
    for path in sorted((directory / "projects").iterdir()):
        if not path.is_dir() and path.suffix != ".yaml":
            raise Error(f"{path}: neither a directory nor a .yaml file")
        name = path.stem
        NAME(f"{path}: the name of the project", name)
        if name in projects:
            raise Error(f"{name}: both a file and a directory")
        files = sorted(path.glob("*.yaml")) if path.is_dir() else [path]
        data = load_files(files, PROJECT_FILE, FORMAT_VERSION)
        projects[name] = _load_project(name, data, files, directory, repository)
        images += _ImageLoader(projects[name], data, distros, bundles).load()

    _check_images(images)
    return Config(distros=distros, projects=projects, images=images)


def _check_distro(where: str, distro: dict[str, Any]) -> None:
    """Keys which have no effect together."""
    if "grow" in distro and "containerdisk" not in distro:
        raise Error(f"{where}: 'grow' needs a 'containerdisk'")
    if "vm_image" in distro and "containerdisk" in distro:
        raise Error(f"{where}: can't have both 'containerdisk' and 'vm_image'")


def format_text(where: str, template: str, **values: str) -> str:
    """Replace the placeholders."""
    try:
        return template.format(**values)
    except KeyError as e:
        raise Error(f"{where}: unknown placeholder {e} in '{template}'") from None
    except (AttributeError, IndexError, ValueError):
        raise Error(f"{where}: invalid placeholder in '{template}'") from None


def _load_project(
    name: str,
    data: dict[str, Any],
    files: list[Path],
    directory: Path,
    repository: str,
) -> Project:
    tools = {
        tool: Tool(
            name=tool,
            project=name,
            bundles=spec["bundles"],
            script=_find_script(name, spec["script"], files, directory),
            binaries=spec["binaries"],
        )
        for tool, spec in data.get("tools", {}).items()
    }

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
        directory=directory,
        repository=repository,
        cleanup_after=data.get("registry", {}).get("cleanup_after", "1w"),
        labels=labels | data.get("labels", {}),
        tools=tools,
    )


def _find_script(project: str, script: str, files: list[Path], directory: Path) -> Path:
    """The script of a tool, its path is relative to the config files."""
    path = files[0].parent / script
    if not path.is_file():
        raise Error(f"{project}: {path} is missing")
    if not path.resolve().is_relative_to(directory.resolve()):
        raise Error(f"{project}: {path} is outside of the config")
    return path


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
        where = f"{self.project.name}: image '{spec['name']}'"
        try:
            kind = Kind(spec.get("kind", Kind.CONTAINER))
        except ValueError:
            raise Error(f"{where}: unknown kind '{spec['kind']}'") from None
        for key in spec:
            if KIND_KEYS.get(key, kind) is not kind:
                raise Error(f"{where}: unknown key '{key}' for kind {kind}")
        if kind is Kind.CROSS and "arches" not in spec:
            raise Error(f"{where}: 'arches' is missing")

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
                _foreign_package(package, cross["dpkg_arch"])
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

        name, description = (
            format_text(where, spec[key], distro=distro, arch=arch)
            for key in ("name", "description")
        )

        tools = []
        for tool in spec.get("tools", []):
            if tool not in self.project.tools:
                raise Error(f"{where}: unknown tool '{tool}'")
            tools.append(self.project.tools[tool])

        return Image(
            project=self.project,
            kind=kind,
            distro=distro,
            family=base.get("family", distro),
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
        """The packages of the bundles, each only once.

        The list of the distro itself replaces the one of its family.
        """
        family = self.distros[distro].get("family", distro)
        packages: dict[str, None] = {}
        for bundle in bundles:
            lists = self.bundles.get(bundle, {})
            if distro not in lists and family not in lists:
                names = f"'{distro}'"
                if family != distro:
                    names += f" or its family '{family}'"
                raise Error(f"{where}: no bundle '{bundle}' for distro {names}")
            packages |= dict.fromkeys(lists.get(distro, lists.get(family, [])))
        return list(packages)


def _foreign_package(package: str, arch: str) -> str:
    """The package for another arch, apt wants <name>:<arch>=<version>."""
    match = re.fullmatch(r"([^=/]*)(.*)", package)
    assert match
    return f"{match[1]}:{arch}{match[2]}"


def _check_images(images: list[Image]) -> None:
    for image in images:
        NAME(f"{image.project.name}: image name", image.name)
    for name, count in Counter(image.name for image in images).items():
        if count > 1:
            raise Error(f"image '{name}' is defined more than once")
    for image in images:
        if len(set(image.binaries)) != len(image.binaries):
            raise Error(f"image '{image.name}': two tools have the same binary")
