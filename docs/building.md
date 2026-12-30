<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Building locally

`generate` renders the Dockerfiles from `config/` and `templates/` and builds
the images. It needs Python 3 with PyYAML and Jinja2:

- Debian, Ubuntu: `apt install python3-yaml python3-jinja2`
- Fedora: `dnf install python3-pyyaml python3-jinja2`

## Commands

| Command | |
|---|---|
| `./generate list` | List the images |
| `./generate generate` | Render the Dockerfiles |
| `./generate prepare` | Render the Dockerfiles and create the VM disks |
| `./generate build` | Do all of it and build the images |
| `./generate tool <tool> <distro>` | Only build a tool, into `bin/` |

`./generate matrix` and `./generate cleanup` are for the workflows.
`./generate <command> --help` shows all options.

## Select images

`list`, `generate`, `prepare` and `build` work on all images, or on a selection:

```
./generate list --distro fedora
./generate build --project nvmetcli --distro debian
./generate build --kind cross --arch armhf
./generate build --name blktests-fedora-containerdisk
```

Without `--kind`, `--arch` or `--name`, `build` only builds the containers. The
cross containers and VM disks have to be asked for.

## Docker or Podman

The default is `sudo docker`. Use `--docker` or the variable `DOCKER` for
something else:

```
./generate build --docker podman --name fedora
DOCKER=docker ./generate build --name fedora
```

A built image has the tag `ci:<image name>`, with a dash instead of a dot:

```
docker run --rm -it ci:nvmetcli-debian bash
```

## Output

Everything for an image is in `build/<image name>/`: the Dockerfile and for a
VM disk the qcow2 file. It isn't checked in.

## Images with a tool

For an image with a [tool](configuration.md#tools), such as `debian`, `build`
first builds the image for the tool, runs the build script in it and copies the
binaries to `bin/`. To use what is already there:

```
./generate tool muon debian
./generate build --no-tools --name debian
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

## This guide

```
python3 -m venv .venv
.venv/bin/pip install -r docs/requirements.txt
.venv/bin/sphinx-build -W -b html docs docs/_build
```
