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
templates/            the Dockerfile of each distro
containerdisks/       own scripts to install into a VM disk, optional
projects/
  nvmetcli.yaml       a project in one file: its images and package lists
  nvme-cli/           the same, split into several files, and a build script
```

`generate` checks the configuration each time it runs. All single values are
strings, so put quotes around something like `"1.0"` or `"yes"`.

## Projects

| Key | Needed | |
|---|---|---|
| [`version`](#version) | yes | Version of the format |
| [`images`](#images) | | The images to build |
| [`bundles`](#bundles) | | Package lists |
| [`tools`](#tools) | | Programs to build from source |
| [`registry`](#registry) | | Where to publish, tags and cleanup |
| [`labels`](#labels) | | Labels of the images |

### version

The version of the format, currently 1. It is needed in each file, also in
`distros.yaml` and `bundles.yaml`. New optional keys can be added to a version. A
change which breaks existing files gets a new version.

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

The defaults fit for a repository on GitHub, so normally nothing is needed here:

| Key | Default | |
|---|---|---|
| `url` | `ghcr.io/<owner>/<repository>` | Where to publish. The workflows can only log in to `ghcr.io` |
| `tags` | `[next]` | Tags of each build |
| `release_tags` | `["{version}", latest]` | Additional tags of a release |
| `cleanup_after` | `1w` | Age after which the [cleanup](workflows.md#cleanup) deletes a build which wasn't released |

`<owner>/<repository>` is the GitHub repository with the projects, so an image is
for example `ghcr.io/linux-nvme/containers/nvme-cli-debian`. It comes from the
variable `GITHUB_REPOSITORY` or the git remote `origin`. This way the images of
two repositories never get the same name, and a fork publishes under its own
account.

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
| `container` | Base image of the containers and the cross containers |
| `containerdisk` | KubeVirt containerDisk, the packages get installed into it |
| `grow` | Partition of the containerDisk to enlarge before installing (`partition`), and by how much (`size`, such as `2G`) |
| `vm_image` | Released VM image, used unchanged for a containerDisk. Has `url`, `sha512` and `version`; `{version}` is replaced in the URL |
| `cross` | For each architecture the Debian name (`dpkg_arch`), the package repository (`apt_repo`) and the packages of the toolchain |

The versions are pinned where a distro has releases, so an update is an
explicit change. Tumbleweed is a rolling release and always the latest.

### Add a distro

A new distro needs an entry in `distros.yaml`, and depending on the kind:

- `container`: a template, `templates/Dockerfile.<distro>.j2`. Start with the one
  of a distro with the same package manager.
- `cross`: a template, `templates/Dockerfile.<distro>-cross.j2`.
- `containerdisk`: a script, `containerdisks/<distro>.sh`. It runs as root in the VM
  disk and gets the packages to install as arguments. ci-containers has those for
  `debian`, `fedora` and `tumbleweed`, see [Scripts for the VM
  disks](#scripts-for-the-vm-disks). Not needed for a `vm_image`.

In ci-containers, add it to the project of the examples as well, pull requests only
build that one. A test fails if a distro or an architecture is missing there.

## Templates

The templates are written in [Jinja](https://jinja.palletsprojects.com). They get:

| Variable | |
|---|---|
| `image.name`, `image.distro`, `image.arch` | What is built |
| `image.base_image` | The base image from `distros.yaml` |
| `image.packages` | All packages, for `cross` with those of the toolchain |
| `image.cross` | The entry of the architecture in `distros.yaml` (only `cross`) |
| `binaries` | The binaries of the [tools](#tools), they are in `bin/` |

A misspelled variable is an error. Each template has to end with
`{% include "labels.j2" %}`.

`labels.j2`, and `Dockerfile.containerdisk.j2` for the VM disks, are part of
ci-containers. A file with the same name in `templates/` replaces them.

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

## Keep it up to date

The commit of the repository says what is in an image: the base images, the
templates and the packages. An update of ci-containers doesn't change them. It can
change how the packages are installed into a VM disk, and the commit also has the
version of ci-containers. So there are two kinds of updates:

| Update | How |
|---|---|
| ci-containers: the workflows, `generate` and the scripts for the VM disks | Dependabot opens a pull request |
| The distros, templates and packages | Change them in the repository |

For a new version of a distro, change its base images in `distros.yaml`, for Fedora
both `container` and `containerdisk`. A `vm_image` also needs the checksum of the
new image. The pull request builds the images and shows whether a package was
renamed or removed.

ci-containers keeps the files in `examples/` up to date and builds them for each
change. To see what is different there, with both repositories next to each other:

```
diff -ru templates ../ci-containers/examples/templates
diff -u distros.yaml ../ci-containers/examples/distros.yaml
```
