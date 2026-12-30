<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Building locally

`generate` renders the Dockerfiles from the configuration and builds the images.
It needs Python 3.12 or newer with PyYAML and Jinja2:

- Debian, Ubuntu: `apt install python3-yaml python3-jinja2`
- Fedora: `dnf install python3-pyyaml python3-jinja2`

It reads the projects from the directory `projects/` in the current directory, and
creates `build/` and `bin/` there. So start it in the repository with the
projects. The distros and the shared bundles are always those of ci-containers:

```
cd containers
../ci-containers/generate list
```

For another directory, use the option `--config` before the command, e.g.
`./generate --config examples/projects list` in ci-containers itself.

The examples below use the images of
[linux-nvme/containers](https://github.com/linux-nvme/containers), and leave out
the path of `generate`.

## Commands

| Command | |
|---|---|
| `./generate list` | List the images |
| `./generate generate` | Render the Dockerfiles |
| `./generate prepare` | Render the Dockerfiles and create the VM disks |
| `./generate build` | Do all of it and build the images |
| `./generate tool <tool> <distro>` | Only build a tool, into `bin/` |

`./generate matrix`, `./generate cleanup` and `./generate release` are for the
workflows. `./generate <command> --help` shows all options.

## Select images

`list`, `generate`, `prepare` and `build` work on all images, or on a selection:

```
./generate list --distro fedora
./generate build --project nvmetcli --distro debian
./generate build --kind cross --arch armhf
./generate build --name nvmetcli-fedora-containerdisk
```

Without `--kind`, `--arch` or `--name`, `build` only builds the containers. The
cross containers and VM disks have to be asked for.

## Docker or Podman

The default is `sudo docker`. Use `--docker` or the variable `DOCKER` for
something else:

```
./generate build --docker podman --name nvme-cli-fedora
DOCKER=docker ./generate build --name nvme-cli-fedora
```

A built image has the tag `ci:<image name>`, with a dash instead of a dot:

```
docker run --rm -it ci:nvmetcli-debian bash
```

## Output

Everything for an image is in `build/<image name>/`: the Dockerfile and for a
VM disk the qcow2 file. It isn't checked in.

## Images with a tool

For an image with a [tool](configuration.md#tools), such as `nvme-cli-debian`,
`build` first builds the staging image, runs the build script in it and copies
the binaries to `bin/`. To use what is already there:

```
./generate tool muon debian
./generate build --no-tools --name nvme-cli-debian
```

## VM disks

Creating a VM disk needs libguestfs and root permissions, the script uses
`sudo`. On Debian and Ubuntu, install:

```
apt install guestfs-tools guestmount libguestfs-xfs
```

The script mounts the disk and runs the package manager of the guest in it.
This takes several minutes. A released VM image, such as the one of FreeBSD, is
only downloaded and verified.

## Working on `generate`

`generate` only starts the code in `src/ci_containers`:

| Module | |
|---|---|
| `config.py` | Load and check the configuration |
| `schema.py` | Checks for the types of the values |
| `build.py` | Render the Dockerfiles, build the images and tools |
| `release.py` | Add the tags of a release to the published images |
| `workflows.py` | The job matrices of the GitHub workflows |
| `cli.py` | The commands and their options |

The linters and pytest are the `dev` group in `pyproject.toml`. Installing it
needs pip 25.1 or newer:

```
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install --group dev jinja2 pyyaml
. .venv/bin/activate
```

Run the same checks as the pull requests:

```
ruff check
ruff format --check
mypy
git ls-files -z '*.sh' | xargs -0 shellcheck
pytest
```

`ruff check --fix` and `ruff format` fix most of what the first two report. The
tests don't build images, they use a stand-in for Docker.

## This guide

```
python3 -m venv .venv
.venv/bin/pip install -r docs/requirements.txt
.venv/bin/sphinx-build -W -b html docs docs/_build
```
