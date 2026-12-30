<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner, SUSE LLC -->
<!-- Author: Daniel Wagner <dwagner@suse.de> -->

# ci-containers

Build, publish and release containers and VM disks for continuous integration
from simple package lists.

A project lists its packages for each distro:

```yaml
version: 1

images:
  - name: "myproject-{distro}"
    description: "myproject CI container ({distro})"
    bundles: [myproject]
    distros: [debian, fedora]

bundles:
  myproject:
    debian: [gcc, git, libssl-dev]
    fedora: [gcc, git, openssl-devel]
```

ci-containers does the rest with GitHub workflows, which the repository of the
project calls:

- containers for Debian, Fedora, openSUSE Tumbleweed and Alpine, cross containers
  based on Ubuntu, and VM disks for KubeVirt
- pull requests build all images, the main branch publishes them
- a release gives the tested images a version, without building them again
- signed attestations of where each image comes from, and what is in a container
- old builds are deleted, releases are kept

[linux-nvme/containers](https://github.com/linux-nvme/containers) has the images
of the Linux NVMe projects. To start with your own, see
[Adding a project](docs/adding-a-project.md).

## Try it

The [example](examples/projects/example) has all kinds of images. This needs
Python 3 with PyYAML and Jinja2, and Docker or Podman:

```
./generate --config examples/projects list
./generate --config examples/projects build --name example-alpine
```

## Documentation

The guide is in [docs](docs/index.md):

- [Using the images](docs/using.md)
- [Adding a project](docs/adding-a-project.md)
- [Configuration](docs/configuration.md)
- [Building locally](docs/building.md)
- [Workflows, releases and cleanup](docs/workflows.md)

Changes are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md).

Report security vulnerabilities as [SECURITY.md](SECURITY.md) describes.
