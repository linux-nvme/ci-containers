<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Adding a project

The images of a project are in a repository of its own. Several projects can
share one, like [linux-nvme/containers](https://github.com/linux-nvme/containers).
In the end it has these files:

```
.github/
  dependabot.yml      updates of ci-containers
  workflows/          four short workflows, they call those of ci-containers
.gitignore            build/ and bin/, which generate creates
distros.yaml          the base images
bundles.yaml          packages for several projects, optional
projects/
  myproject.yaml      the images and their packages
```

## 1. Copy the distros

Start with those of the
[examples](https://github.com/linux-nvme/ci-containers/tree/main/examples). With
ci-containers checked out next to the new repository:

```
cp ../ci-containers/examples/{distros.yaml,bundles.yaml} .
printf '/build/\n/bin/\n' > .gitignore
```

Remove the distros you don't need from `distros.yaml`. It can have
[several versions](configuration.md#several-versions-of-a-distro) of one. For containers only,
`bundles.yaml` isn't needed. The files are yours from then on, change them as you
like. ci-containers has the Dockerfiles, which can be
[replaced or extended](configuration.md#templates).
[Keep them up to date](configuration.md#keep-it-up-to-date) describes how to get
later changes.

## 2. Write the package lists

For a project `myproject`, create `projects/myproject.yaml`:

```yaml
version: 1

images:
  - name: "myproject-{distro}"
    description: "myproject CI container ({distro})"
    bundles: [myproject]
    distros: [debian, fedora]

bundles:
  myproject:
    debian:
      - gcc
      - git
      - libssl-dev
    fedora:
      - gcc
      - git
      - openssl-devel
```

`version` is the version of the [format](configuration.md#version). This defines
two images, `myproject-debian` and `myproject-fedora`. Each gets the packages of
the bundle `myproject`. A bundle needs a package list for each distro it is used
with. An image can have several bundles, also
[those of `bundles.yaml`](configuration.md#shared-bundles).

Name the images `<project>-<distro>`, with the type at the end if there is one:

| Image | Name |
|---|---|
| Container | `myproject-debian` |
| VM disk | `myproject-fedora-containerdisk` |
| Cross container | `myproject-ubuntu-cross-armhf` |

A name can only be used once in a repository.

## 3. Check it

```
../ci-containers/generate list
../ci-containers/generate generate
```

A mistake, for example an unknown key or a bundle without a list for one of the
distros, is reported. The Dockerfiles are in `build/<image name>/`.

To build one of the images, with Docker or Podman:

```
../ci-containers/generate build --docker podman --name myproject-debian
```

[Building locally](building.md) has the details.

The project of the
[examples](https://github.com/linux-nvme/ci-containers/tree/main/examples/projects/example)
has all kinds of images, and a tool which is built from source.

## 4. Add the workflows

Copy the four workflows and `dependabot.yml` from
[Set up a repository](workflows.md#set-up-a-repository).
With the first push to `main` the images are published with the tag `next`, at
`ghcr.io/<owner>/<repository>/<image name>`. Make the new packages public if they
aren't.

From then on a pull request builds all images without publishing them. A package
which doesn't exist in one of the distros fails there.

## 5. Make a release

The tag `latest` exists after the first [release](workflows.md#release). Before it,
protect the git tags `v*` with a ruleset in the settings of the repository:
restrict updates and deletions, but not creations, as the workflow creates the
tag.

## Large projects

Instead of a file, a project can be a directory with several files. They are
merged, and the names of the files don't matter. Each has its own `version`.
nvme-cli keeps its package lists separate this way:

```
projects/nvme-cli/
  images.yaml
  bundles.yaml
```

## Different packages for a distro

Use more than one entry with the same `name`, each with its own distros:

```yaml
version: 1

images:
  - name: "myproject-{distro}"
    description: "myproject CI container ({distro})"
    bundles: [myproject, docs]
    distros: [debian]

  - name: "myproject-{distro}"
    description: "myproject CI container ({distro})"
    bundles: [myproject]
    distros: [fedora]
```

## A VM disk

With `kind: containerdisk` the packages are installed into a VM image.
ci-containers has the scripts for Debian, Fedora and Tumbleweed, another distro
[needs its own](configuration.md#scripts-for-the-vm-disks):

```yaml
version: 1

images:
  - name: "myproject-{distro}-containerdisk"
    kind: containerdisk
    description: "KubeVirt containerDisk for myproject CI ({distro})"
    bundles: [myproject, kubevirt-runner]
    distros: [fedora]
```

The bundle `kubevirt-runner` of the examples has the packages
[blktests-ci](https://github.com/linux-blktests/blktests-ci) needs to run CI jobs
in the VM.

## Cross containers

With `kind: cross` there is one image for each architecture:

```yaml
version: 1

images:
  - name: "myproject-{distro}-cross-{arch}"
    kind: cross
    description: "myproject cross build container ({distro}, {arch})"
    bundles: [cross-tools]
    foreign_packages: [libssl-dev]
    distros: [ubuntu]
    arches: [armhf, s390x]

bundles:
  cross-tools:
    ubuntu: [meson, git, pkg-config]
```

The toolchain is added automatically. `foreign_packages` are installed for the
target architecture, here as `libssl-dev:armhf` and `libssl-dev:s390x`.
