<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Configuration

All configuration is in `config/`. The script `generate` and the GitHub
workflows only follow it, they know nothing about the projects.

```
config/
  registry.yaml       where to publish, tags, cleanup, labels
  distros.yaml        base images, VM images and cross toolchains
  bundles.yaml        package lists for all projects
  projects/
    nvmetcli.yaml     a project: its images and package lists
    nvme-cli/*.yaml   the same, split into several files
```

`generate` checks the configuration each time it runs.

## Projects

A project has up to three keys: `images`, `bundles` and `tools`.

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
| `tool` | | Install a [tool](#tools) (only `container`) |
| `arches` | for `cross` | Architectures from `distros.yaml` (only `cross`) |
| `foreign_packages` | | Packages for the target architecture (only `cross`) |
| `release_tags` | | Tags of a release, instead of those in `registry.yaml` |
| `cleanup` | | `false`: never delete old versions from the registry |

### bundles

Package lists, one for each distro. A package can be in several bundles of an
image. The bundles of a project can't be used by other projects.

### tools

A tool is a program which is built from source and then copied into other
images. It is built inside an image of its own:

```yaml
images:
  - name: "{distro}.staging"
    description: "Staging container to build the muon and samurai tools ({distro})"
    bundles: [muon]
    distros: [debian]
    release_tags: [main]

tools:
  muon:
    image: "{distro}.staging"
    script: scripts/build-muon.sh
    binaries: [samu, muon]
```

`script` runs in the image and has to leave the `binaries` in the directory
`bin/`. An image of any project gets them in `/usr/bin` with `tool: muon`. The
tool needs an image for each distro it is used with.

## Shared bundles

`bundles.yaml` has the package lists for all projects, for example `python`,
`docs` or `analyzers`. Move a bundle there when a second project needs it.

## Distros

`distros.yaml` defines what the images are based on:

| Key | |
|---|---|
| `container` | Base image of the containers and the cross containers |
| `containerdisk` | KubeVirt containerDisk, the packages get installed into it |
| `vm_image` | Released VM image, used unchanged for a containerDisk. Has `url`, `sha512` and `version`; `{version}` is replaced in the URL |
| `cross` | For each architecture the Debian name (`dpkg_arch`), the package repository (`apt_repo`) and the packages of the toolchain |

The versions are pinned where a distro has releases, so an update is an
explicit change. Tumbleweed is a rolling release and always the latest.

### Add a distro

A new distro needs an entry in `distros.yaml`, and depending on the kind:

- `container`: a template, `templates/Dockerfile.<distro>.j2`. Start with the
  one of a distro with the same package manager.
- `cross`: a template, `templates/Dockerfile.<distro>-cross.j2`.
- `containerdisk`: the commands to install packages, in
  `scripts/build-containerdisk.sh`. Not needed for a `vm_image`.

## Registry

`registry.yaml` has the address of the registry, the tags, the rules for the
[cleanup](workflows.md#cleanup) and the labels of the images.

To publish the images of a fork, change `account`, `url` and the labels. The
workflows can only log in to `ghcr.io`.
