<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Configuration

The configuration is a directory, normally the top of a repository. ci-containers
has none for real images, only the
[examples](https://github.com/linux-nvme/ci-containers/tree/main/examples) to start
with:

```
distros.yaml          base images, VM images and cross toolchains
bundles.yaml          package lists for all projects, optional
templates/            own Dockerfile templates, optional
containerdisks/       own scripts to install into a VM disk, optional
projects/
  nvmetcli.yaml       a project in one file: its images and package lists
  nvme-cli/           the same, split into several files, and a build script
```

`generate` checks the configuration each time it runs. All single values are
strings, so put quotes around something like `"1.0"` or `"yes"`. The names of projects,
images, tools and distros only have the characters a-z and 0-9, and `.`, `_` or `-`
between them. The other values are checked as well, and only have the characters they
need: they end up in commands and Dockerfiles, and nothing should be hidden from a
review. If something useful is rejected, please open an issue.

## Projects

| Key | Needed | |
|---|---|---|
| [`version`](#version) | yes | Version of the format |
| [`images`](#images) | | The images to build |
| [`bundles`](#bundles) | | Package lists |
| [`tools`](#tools) | | Programs to build from source |
| [`registry`](#registry) | | When to delete old builds |
| [`labels`](#labels) | | Labels of the images |

### version

The version of the format, currently 1. It is needed in each file, also in
`distros.yaml` and `bundles.yaml`. See [What stays stable](#what-stays-stable).

### images

A list of images. An entry stands for one image for each of its distros, and
for `cross` for each arch.

| Key | Needed | |
|---|---|---|
| `name` | yes | Name in the registry. `{distro}` and `{arch}` are replaced |
| `description` | yes | For the label of the image, with the same replacements |
| `distros` | yes | Distros from `distros.yaml` |
| `kind` | | `container` (default), `cross` or `containerdisk` |
| `bundles` | | Package lists, from the project or shared ones |
| `tools` | | Install these [tools](#tools) (only `container`) |
| `arches` | for `cross` | Architectures from `distros.yaml` (only `cross`) |
| `foreign_packages` | | Packages for the target architecture (only `cross`) |

### bundles

Package lists, one for each distro. A package can be in several bundles of an
image. The bundles of a project can't be used by other projects.

An entry is one package, in any form the package manager of the distro takes. This
can also have a version, such as `gcc=4:14.2.0-1` for Debian or `gcc-15.1.1` for
Fedora. But most distros soon remove old versions from their servers, and then the
build fails. To keep using the same packages, use a released image: it is never
changed or deleted, and has a signed list of its packages.

### tools

A tool is a program which is built from source and then copied into the images
of the project. It is built in a staging image, which has the packages of its
bundles and isn't published:

```yaml
tools:
  muon:
    bundles: [muon]
    script: build-muon.sh
    binaries: [samu, muon]
```

`script` runs in the staging image and has to leave the `binaries` in the
directory `bin/`. Its path is relative to the config file. An image with
`tools: [muon]` gets them in `/usr/bin`. All three keys are needed, and the
bundles need a list for each distro the tool is used with.

### registry

| Key | Default | |
|---|---|---|
| `cleanup_after` | `1w` | Age after which the [cleanup](workflows.md#cleanup) deletes a build which wasn't released, in days or weeks: `10d`, `2w` |

The images are published at `ghcr.io/<owner>/<repository>/<image name>`, for
example `ghcr.io/linux-nvme/containers/nvme-cli-debian`. This is the GitHub
repository with the projects, from the variable `GITHUB_REPOSITORY` or the git
remote `origin`. This way the images of two repositories never get the same name,
and a fork publishes under its own account. Each build gets the tag `next`, a
release its version and `latest`.

### labels

All images have a title and a description. The labels
`org.opencontainers.image.source`, `url` and `vendor` have the GitHub repository
and its owner. A published image also has the commit it was built from, in
`org.opencontainers.image.revision`. `labels` replaces them or adds others:

```yaml
labels:
  org.opencontainers.image.vendor: "My project"
```

## Shared bundles

`bundles.yaml` has the package lists for all projects of the repository, in the key
`bundles`. Move a bundle there when a second project needs it. A project can't
define a bundle with the name of a shared one.

## Distros

`distros.yaml` defines what the images are based on:

| Key | |
|---|---|
| `family` | For [another version](#several-versions-of-a-distro) of a distro |
| `container` | Base image of the containers and the cross containers |
| `containerdisk` | KubeVirt containerDisk, the packages get installed into it |
| `grow` | Partition of the containerDisk to enlarge before installing (`partition`), and by how much (`size`, such as `2G`) |
| `vm_image` | Released VM image, used unchanged for a containerDisk. Has `url`, `sha512` and `version`; `{version}` is replaced in the URL |
| `cross` | For each architecture the Debian name (`dpkg_arch`), the package repository (`apt_repo`) and the packages of the toolchain |

The versions are pinned where a distro has releases, so an update is an
explicit change. Tumbleweed is a rolling release and always the latest.

### Several versions of a distro

Each version is a distro with its own name. `family` says which distro it belongs
to:

```yaml
version: 1

distros:
  debian:
    container: "debian:trixie-slim"

  debian-12:
    family: debian
    container: "debian:bookworm-slim"
```

An image with `distros: [debian, debian-12]` and the name `myproject-{distro}` is
then built as `myproject-debian` and `myproject-debian-12`. Both use the package
lists, the template and the VM disk script of `debian`.

If a package has another name in one version, put it into a bundle of its own. A
list for `debian-12` replaces the one for `debian`:

```yaml
bundles:
  myproject:
    debian: [gcc, git]
  myproject-python:
    debian: [python3.13-dev]
    debian-12: [python3.11-dev]
```

In the same way, `templates/Dockerfile.debian-12.j2` and
`containerdisks/debian-12.sh` are used instead of those for `debian`.

The family doesn't need to be a distro itself: with only `debian-12` and `debian-13`
the names of all images have the version. It also works for a distro derived from
another one, such as Rocky Linux with `family: fedora`. The base images and `cross`
aren't taken from the family.

### Add a distro

A new distro needs an entry in `distros.yaml`, and depending on the kind:

- `container`: a template, `templates/Dockerfile.<distro>.j2`. ci-containers has
  those for `debian`, `fedora`, `tumbleweed` and `alpine`, see
  [Templates](#templates). For another one, start with that of a distro with the same
  package manager.
- `cross`: a template, `templates/Dockerfile.<distro>-cross.j2`. ci-containers has
  the one for `ubuntu`.
- `containerdisk`: a script, `containerdisks/<distro>.sh`. It runs as root in the VM
  disk and gets the packages to install as arguments. ci-containers has those for
  `debian`, `fedora` and `tumbleweed`, see [Scripts for the VM
  disks](#scripts-for-the-vm-disks). Not needed for a `vm_image`.

In ci-containers, add it to the project of the examples as well, pull requests only
build that one. A test fails if a distro or an architecture is missing there.

## Templates

The Dockerfiles are made from [Jinja](https://jinja.palletsprojects.com) templates.
Those in
[src/ci_containers/templates](https://github.com/linux-nvme/ci-containers/tree/main/src/ci_containers/templates)
are part of ci-containers. They set an English UTF-8 locale and UTC as the time zone,
and install the packages and the [tools](#tools).

A file with the same name in `templates/` of the configuration is used instead. It
can extend the one of ci-containers, with `ci-containers/` in front of the name, and
change only some of its blocks:

| Block | |
|---|---|
| `env` | The locale and the time zone |
| `install` | The installation of the packages |
| `extra` | Empty, for additional steps after the installation |

`{{ super() }}` keeps the content of the block. For example, to set another time zone
and add a user to all Debian containers, `templates/Dockerfile.debian.j2`:

```dockerfile
{% extends "ci-containers/Dockerfile.debian.j2" %}

{% block env %}
{{ super() }}
ENV TZ=Europe/Berlin
{% endblock %}

{% block extra %}
RUN useradd --create-home ci
{% endblock %}
```

Without `extends` the file replaces the whole template. It has to end with
`{% include "labels.j2" %}`, and doesn't get later fixes from ci-containers.

`labels.j2` and the `Dockerfile.containerdisk.j2` of the VM disks can be replaced as
well, but have no blocks.

A template applies to all images of the distro in the repository. For a difference
between images, use `image.name` in a condition. The variables are:

| Variable | |
|---|---|
| `image.name`, `image.distro`, `image.arch` | What is built |
| `image.family` | The [family](#several-versions-of-a-distro) of the distro, without one the distro itself |
| `image.base_image` | The base image from `distros.yaml` |
| `image.packages` | All packages, for `cross` with those of the toolchain |
| `image.cross` | The entry of the architecture in `distros.yaml` (only `cross`) |
| `binaries` | The binaries of the [tools](#tools), they are in `bin/` |

A misspelled variable is an error. Write a package as `{{ pkg | quote }}`, so that the
shell doesn't interpret a character like `>` in it.

## Scripts for the VM disks

The packages are installed into a VM disk with the script of its distro. Those in
[scripts/containerdisks](https://github.com/linux-nvme/ci-containers/tree/main/scripts/containerdisks)
are part of ci-containers. A `containerdisks/<distro>.sh` in the configuration
replaces the one of ci-containers, for all VM disks of this distro.

For example, to also enable a service in the Debian disks, start with a copy, with
ci-containers checked out next to the repository:

```
mkdir -p containerdisks
cp ../ci-containers/scripts/containerdisks/debian.sh containerdisks/
echo 'systemctl enable ssh.service' >> containerdisks/debian.sh
```

The script runs as root in a chroot of the disk, which isn't booted, and gets the
packages as arguments. Keep what the original does besides the installation, without
it some disks don't boot. Later fixes in ci-containers have to be added to the copy.

If the workflow for pull requests only runs for some `paths`, they have to include
`containerdisks/**`.

## What stays stable

Within a major version of ci-containers, an update doesn't break a repository which
uses only what this guide describes:

- the format of the YAML files. New optional keys can be added, and more values can
  be allowed. Everything else needs a new `version` of the format.
- the names of the templates, their blocks, and the variables listed under
  [Templates](#templates)
- the names of the scripts for the VM disks and how they are run
- the names and inputs of the [workflows](workflows.md#set-up-a-repository), and the
  permissions they need
- the URLs and tags of the images

What the templates and scripts do can change, for example to work with a new version
of a distro. The pull request with the update builds all images with it.

## Keep it up to date

The commit of the repository says what is in an image: it has the base images, the
packages and the version of ci-containers. An update of ci-containers can change how
an image is built, but not the base images and packages. So there are two kinds of
updates:

| Update | How |
|---|---|
| ci-containers: the workflows, `generate`, the templates and the scripts for the VM disks | Dependabot opens a pull request |
| The distros and packages, and own templates and scripts | Change them in the repository |

For a new version of a distro, change its base images in `distros.yaml`, for Fedora
both `container` and `containerdisk`. A `vm_image` also needs the checksum of the
new image. The pull request builds the images and shows whether a package was
renamed or removed.

ci-containers keeps the distros in `examples/` up to date and builds them for each
change. To see what is different there, with both repositories next to each other:

```
diff -u distros.yaml ../ci-containers/examples/distros.yaml
```
