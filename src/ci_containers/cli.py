# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""
ci-containers build tool.

Renders the Dockerfiles from the config and builds the images. The config is a
directory with distros.yaml and projects/. The files are created in
the current directory, in build/ and bin/. This script knows the kinds of images,
but nothing about the distros and the projects:

  container      a container with the packages of its bundles
  cross          the same with a cross toolchain, one for each arch
  containerdisk  a KubeVirt VM disk

Run `./generate <subcommand> --help` for the options of each subcommand.
"""

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from . import build, release, workflows
from .config import Config, Image, Kind, is_config, load_config
from .errors import Error

type Command = Callable[[Config, argparse.Namespace], None]


def select(config: Config, args: argparse.Namespace) -> list[Image]:
    """The images which match the options."""
    images = [
        image
        for image in config.images
        # The staging images are built together with the tools.
        if (args.name or not image.staging)
        and args.project in (None, image.project.name)
        and args.kind in (None, image.kind)
        and args.distro in (None, image.distro)
        and args.arch in (None, image.arch)
        and args.name in (None, image.name)
    ]
    if not images:
        raise Error("no image matches the given options")
    return images


def cmd_list(config: Config, args: argparse.Namespace) -> None:
    for i in select(config, args):
        line = f"{i.name:36} {i.project.name:10} {i.kind:14} {i.distro:11} {i.arch}"
        print(line.rstrip())


def cmd_generate(config: Config, args: argparse.Namespace) -> None:
    for image in select(config, args):
        build.write_dockerfile(image)


def cmd_prepare(config: Config, args: argparse.Namespace) -> None:
    for image in select(config, args):
        build.prepare(image, args.docker)


def cmd_build(config: Config, args: argparse.Namespace) -> None:
    # The other kinds take long or need root, only build them if asked for.
    if not (args.kind or args.name or args.arch):
        args.kind = Kind.CONTAINER
    for image in select(config, args):
        build.build_image(config, image, args.docker, build_tools=not args.no_tools)


def cmd_tool(config: Config, args: argparse.Namespace) -> None:
    found = {
        staging.name: (tool, staging)
        for image in config.images
        for tool, staging in config.staging_images(image)
        if (tool.name, staging.distro) == (args.tool, args.distro)
        and args.project in (None, image.project.name)
    }
    if not found:
        raise Error(f"no image uses '{args.tool}' for distro '{args.distro}'")
    if len(found) > 1:
        raise Error(f"several projects have a tool '{args.tool}', use --project")
    ((tool, staging),) = found.values()
    if not args.no_image:
        build.build_image(config, staging, args.docker)
    build.build_tool(tool, staging, args.docker)


def cmd_matrix(config: Config, args: argparse.Namespace) -> None:
    print(json.dumps(workflows.build_matrix(config)))


def cmd_release(config: Config, args: argparse.Namespace) -> None:
    release.check_version(args.version)
    signer = args.tool.partition("@")[0]
    candidates = release.find_candidates(config, args.revision, signer, args.docker)
    release.publish(candidates, args.version, args.docker, dry_run=args.dry_run)
    if args.notes:
        args.notes.write_text(release.notes(candidates, args.tool), encoding="utf-8")


def cmd_cleanup(config: Config, args: argparse.Namespace) -> None:
    print(json.dumps(workflows.cleanup_matrix(config)))


def _config_option() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(),
        metavar="DIR",
        help="Directory with the config (default: the current one)",
    )
    return parser


def build_parser(config: Config) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="generate",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[_config_option()],
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    selection = argparse.ArgumentParser(add_help=False)
    group = selection.add_argument_group("selection (default: all images)")
    group.add_argument("--project", choices=list(config.projects))
    group.add_argument("--kind", choices=[kind.value for kind in Kind])
    group.add_argument("--distro", choices=list(config.distros))
    arches = {image.arch for image in config.images if image.arch}
    group.add_argument("--arch", choices=sorted(arches))
    group.add_argument("--name", help="Name of the image, see `./generate list`")

    docker = argparse.ArgumentParser(add_help=False)
    docker.add_argument(
        "--docker",
        default=os.environ.get("DOCKER", "sudo docker"),
        help="Container command (default: $DOCKER or 'sudo docker')",
    )

    def add(
        name: str,
        func: Command,
        text: str,
        parents: Sequence[argparse.ArgumentParser] = (),
    ) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=text, description=text, parents=parents)
        p.set_defaults(func=func)
        return p

    add("list", cmd_list, "List the images.", [selection])
    add("generate", cmd_generate, "Render the Dockerfiles.", [selection])
    add(
        "prepare",
        cmd_prepare,
        "Render the Dockerfiles and create the VM disks.",
        [selection, docker],
    )
    p = add(
        "build",
        cmd_build,
        "Prepare and build the images, and the tools they need. Without --kind, "
        "--arch or --name only those of kind container.",
        [selection, docker],
    )
    p.add_argument(
        "--no-tools",
        action="store_true",
        help="Don't build the tools, use those in bin/",
    )
    p = add(
        "tool",
        cmd_tool,
        "Build a tool in its staging image and copy it to bin/.",
        [docker],
    )
    p.add_argument(
        "--no-image",
        action="store_true",
        help="Don't build the staging image, use the local one",
    )
    p.add_argument(
        "--project",
        choices=list(config.projects),
        help="Needed if several projects have a tool with this name",
    )
    p.add_argument("tool")
    p.add_argument("distro", choices=list(config.distros))
    add("matrix", cmd_matrix, "Print the GitHub Actions job matrices as JSON.")
    p = add(
        "release",
        cmd_release,
        "Add the tags of a release to the published images, for the release workflow. "
        "Changes nothing if one of them wasn't built from the revision.",
        [docker],
    )
    p.add_argument("--revision", required=True, help="Commit which is released")
    p.add_argument(
        "--tool",
        default="linux-nvme/ci-containers",
        metavar="REPOSITORY[@COMMIT]",
        help="Repository with the workflow which built the images (default: %(default)s)",
    )
    p.add_argument("--dry-run", action="store_true", help="Only check the images")
    p.add_argument("--notes", type=Path, help="Write the list of the images to a file")
    p.add_argument("version", help="Such as v2.0")
    add("cleanup", cmd_cleanup, "Print the job matrix of the cleanup workflow as JSON.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the tool and return its exit code."""
    try:
        # The options depend on the config, so it is needed before all others.
        options, others = _config_option().parse_known_args(argv)
        if {"-h", "--help"} & set(others) and not is_config(options.config):
            # The help is also there without a config.
            config = Config(distros={}, projects={}, images=[])
        else:
            config = load_config(options.config)
        args = build_parser(config).parse_args(argv)
        args.func(config, args)
    except subprocess.CalledProcessError as e:
        # The command has printed what went wrong.
        return e.returncode
    except (Error, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0
