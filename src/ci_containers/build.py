# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""Render the Dockerfiles and build the images and tools."""

import os
import re
import shlex
import subprocess
from collections.abc import Mapping
from pathlib import Path

from jinja2 import (
    ChoiceLoader,
    Environment,
    FileSystemLoader,
    PrefixLoader,
    StrictUndefined,
    TemplateNotFound,
    TemplatesNotFound,
)

from .config import ROOT, Config, Image, Kind, Tool
from .errors import Error

# The templates for all configs. One in the config replaces the one with the same
# name here, and can extend it as "ci-containers/<name>".
TEMPLATE_DIR = Path(__file__).parent / "templates"
SCRIPT_DIR = ROOT / "scripts"
BIN_DIR = Path("bin")


def run(*cmd: str | Path, env: Mapping[str, str] | None = None) -> None:
    """Print a command and run it."""
    args = _print_command(cmd)
    subprocess.run(args, check=True, env=env)


def run_output(*cmd: str | Path) -> str:
    """Print a command, run it and return its output."""
    args = _print_command(cmd)
    result = subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE)
    return result.stdout.strip()


def _print_command(cmd: tuple[str | Path, ...]) -> list[str]:
    args = [str(arg) for arg in cmd]
    print(f"+ {shlex.join(args)}", flush=True)
    return args


def render(image: Image) -> str:
    """The Dockerfile of the image."""
    if image.kind is Kind.CONTAINERDISK:
        templates = ["Dockerfile.containerdisk.j2"]
    else:
        suffix = "-cross" if image.kind is Kind.CROSS else ""
        templates = [f"Dockerfile.{name}{suffix}.j2" for name in image.distro_names]
    directory = image.project.directory / "templates"
    env = Environment(
        loader=ChoiceLoader(
            [
                FileSystemLoader([directory, TEMPLATE_DIR]),
                PrefixLoader({"ci-containers": FileSystemLoader(TEMPLATE_DIR)}),
            ]
        ),
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
    )
    # Packages can have e.g. a > in front of the version.
    env.filters["quote"] = shlex.quote
    env.filters["label"] = _quote_label
    try:
        return env.select_template(templates).render(
            image=image, labels=image.project.labels, binaries=image.binaries
        )
    except TemplatesNotFound:
        paths = " or ".join(str(directory / name) for name in templates)
        raise Error(f"image '{image.name}': {paths} is missing") from None
    except TemplateNotFound as e:
        path = directory / str(e.name)
        raise Error(f"image '{image.name}': {path} is missing") from None


def _quote_label(value: str) -> str:
    """The value of a label in a Dockerfile, without replacing variables."""
    return '"' + re.sub(r'([\\"$])', r"\\\1", value) + '"'


def write_dockerfile(image: Image) -> None:
    """Render the Dockerfile into the build directory of the image."""
    text = render(image)
    image.build_dir.mkdir(parents=True, exist_ok=True)
    image.dockerfile.write_text(text, encoding="utf-8")
    print(f"Generated {image.dockerfile}", flush=True)


def install_script(image: Image) -> Path:
    """The script which installs the packages into the VM disk.

    Like a template, one in the config replaces the one of ci-containers.
    """
    paths = [Path("containerdisks") / f"{name}.sh" for name in image.distro_names]
    for path in paths:
        for directory in image.project.directory, SCRIPT_DIR:
            if (directory / path).is_file():
                return directory / path
    missing = " or ".join(str(image.project.directory / path) for path in paths)
    raise Error(f"image '{image.name}': {missing} is missing")


def prepare(image: Image, docker: str) -> None:
    """Create everything the build of the image needs."""
    write_dockerfile(image)
    if image.kind is not Kind.CONTAINERDISK:
        return

    disk = image.build_dir / image.disk
    if image.vm_image:
        run(
            SCRIPT_DIR / "fetch-vm-image.sh",
            image.vm_image_url,
            image.vm_image["sha512"],
            disk,
        )
    else:
        grow = image.grow
        script = install_script(image)
        run(
            SCRIPT_DIR / "build-containerdisk.sh",
            *(["--grow", grow["partition"], grow["size"]] if grow else []),
            image.base_image,
            script,
            disk,
            *image.packages,
            env=os.environ | {"DOCKER": docker},
        )


def build_image(
    config: Config, image: Image, docker: str, *, build_tools: bool = True
) -> None:
    """Build the image, and by default the tools it needs."""
    if build_tools:
        for tool, staging in config.staging_images(image):
            build_image(config, staging, docker)
            build_tool(tool, staging, docker)
    prepare(image, docker)
    run(
        *docker.split(),
        "build",
        "-f",
        image.dockerfile,
        "-t",
        image.local_tag,
        image.context,
    )


def build_tool(tool: Tool, staging: Image, docker: str) -> None:
    """Build the tool in its staging image and copy it to bin/."""
    command = docker.split()
    script = f"/build/{tool.script.name}"
    container = run_output(
        *command, "create", "-w", "/build", staging.local_tag, script
    )
    try:
        run(*command, "cp", tool.script, f"{container}:{script}")
        run(*command, "start", "-a", container)
        BIN_DIR.mkdir(exist_ok=True)
        for binary in tool.binaries:
            run(*command, "cp", f"{container}:/build/bin/{binary}", BIN_DIR / binary)
    finally:
        subprocess.run(
            [*command, "rm", "-f", container], stdout=subprocess.DEVNULL, check=False
        )
