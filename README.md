<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner, SUSE LLC -->
<!-- Author: Daniel Wagner <dwagner@suse.de> -->

# ci-containers

Build, publish and release containers and VM disks for continuous integration
from simple package lists.

A project has a repository with the configuration of its images. It lists the
packages for each distro:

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

The base images and a Dockerfile template for each distro are in the same
repository, so it has everything which decides what is in an image. Start with
those of the [examples](examples): containers for Debian, Fedora, openSUSE
Tumbleweed and Alpine, cross containers based on Ubuntu, and VM disks for
KubeVirt.

ci-containers does the rest with GitHub workflows, which the repository calls:

- pull requests build all images, the main branch publishes them
- a release gives the tested images a version, without building them again
- signed attestations of where each image comes from, and what is in a container
- old builds are deleted, releases are kept

[linux-nvme/containers](https://github.com/linux-nvme/containers) has the images
of the Linux NVMe projects. To start with your own, see
[Adding a project](docs/adding-a-project.md).

## Try it

The [examples](examples) have all kinds of images. This needs Python 3 with PyYAML
and Jinja2, and Docker or Podman:

```
./generate --config examples list
./generate --config examples build --name example-alpine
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
