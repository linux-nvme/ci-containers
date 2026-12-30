<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner, SUSE LLC -->
<!-- Author: Daniel Wagner <dwagner@suse.de> -->

# ci-containers
Pre-built containers and VM disks for continuous integration, published at
`ghcr.io/linux-nvme`. They are made for the Linux NVMe tooling, but any project
can add its own.

## Configuration

Everything which is specific to a project or a distro is in `config/`. The
`generate` script and the GitHub workflows only follow it.

```
config/
  registry.yaml       where to publish, tags, cleanup rules, labels
  distros.yaml        base images, VM images and cross toolchains
  bundles.yaml        package lists for all projects
  projects/
    nvmetcli.yaml     a project: its images and package lists
    nvme-cli/*.yaml   the same, split into several files
```

### Add a project

Add `config/projects/<project>.yaml`:

```yaml
images:
  - name: "myproject-{distro}"
    description: "myproject CI container ({distro})"
    bundles: [myproject, python]
    distros: [debian, fedora]

bundles:
  myproject:
    debian: [gcc, libfoo-dev]
    fedora: [gcc, libfoo-devel]
```

This is all, the workflows build and publish the images after the merge. The
pull request checks the config and builds all images without publishing them.

An image has these keys:

| Key | |
|---|---|
| `name` | Name in the registry, `{distro}` and `{arch}` are replaced |
| `kind` | `container` (default), `cross` or `containerdisk` |
| `description` | For the image label |
| `bundles` | Package lists, from the project or `config/bundles.yaml` |
| `distros` | One image for each, see `config/distros.yaml` |
| `tool` | Copy a tool built by another project, e.g. `muon` (only `container`) |
| `arches` | One image for each (only `cross`) |
| `foreign_packages` | Packages to install for the arch (only `cross`) |
| `release_tags` | Instead of those in `config/registry.yaml` |
| `cleanup` | `false`: never delete old versions from the registry |

A `containerdisk` is a VM disk for [KubeVirt](https://kubevirt.io).

A new distro needs an entry in `config/distros.yaml` and a template,
`templates/Dockerfile.<distro>.j2`.

## Build

```
./generate list                                 # list the images
./generate generate                             # render every Dockerfile
./generate build                                # build all containers
./generate build --project nvmetcli --distro fedora
./generate build --kind cross --arch armhf
./generate build --name blktests-fedora-containerdisk
```

The options to select images are the same for `list`, `generate`, `prepare` and
`build`. Without `--kind`, `--arch` or `--name`, `build` skips the cross
containers and the VM disks. The container command is `$DOCKER` or
`sudo docker`, `--docker` overrides it.

For an image with a `tool`, `build` first builds the image for building the
tool, e.g. `debian.staging`, runs the build script in it and copies the
binaries to `bin/`. The template then copies them into the image. `./generate
tool muon debian` only builds the tool, and `build --no-tools` uses what is in
`bin/`. The workflows do these steps in separate jobs.

The output is in `build/<image name>/` and not checked in, so it can't get
stale. The workflows generate it right before the build.
