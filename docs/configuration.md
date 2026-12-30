<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Configuration

The script `generate` and the GitHub workflows only follow the configuration,
they know nothing about the projects.

Each project has its images and package lists in its own repository:

```
projects/
  nvmetcli.yaml       a project in one file
  nvme-cli/           the same, split into several files, and a build script
```

What all projects share is in ci-containers:

```
config/
  distros.yaml        base images, VM images and cross toolchains
  bundles.yaml        package lists for all projects
  templates/          the Dockerfile of each distro
  containerdisks/     the script of each distro to install into a VM disk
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

The version of the format, currently 1. It is needed in each file. New optional
keys can be added to a version. A change which breaks existing files gets a new
version.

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

`bundles.yaml` has the package lists which make sense for any project. This is
only `kubevirt-runner`, the tools blktests-ci needs to run CI jobs in a VM. All
others belong to the project. A project can't define a bundle with the name of a
shared one.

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

- `container`: a template, `config/templates/Dockerfile.<distro>.j2`. Start with
  the one of a distro with the same package manager.
- `cross`: a template, `config/templates/Dockerfile.<distro>-cross.j2`.
- `containerdisk`: a script, `config/containerdisks/<distro>.sh`. It runs as root
  in the VM disk and gets the packages to install as arguments. Not needed for a
  `vm_image`.

Add it to the project in `examples/` as well, pull requests only build that one. A
test fails if a distro or an architecture is missing there.
