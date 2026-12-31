<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner, SUSE LLC -->
<!-- Author: Daniel Wagner <dwagner@suse.de> -->

# ci-containers

Build, publish and release containers and VM disks for continuous integration
from simple package lists.

A project has a repository with the configuration of its images. This is a complete
one, for a container with Debian and one with Fedora. It has four files.

`distros.yaml`, the base images:

```yaml
version: 1

distros:
  debian:
    container: "debian:trixie-slim"
  fedora:
    container: "fedora:45"
```

`templates/Dockerfile.debian.j2`, the Dockerfile for Debian:

```dockerfile
FROM {{ image.base_image }}

RUN apt-get update && \
    apt-get install --no-install-recommends -y {{ image.packages | join(" ") }} && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /build
{% include "labels.j2" %}
```

`templates/Dockerfile.fedora.j2`, the one for Fedora:

```dockerfile
FROM {{ image.base_image }}

RUN dnf install -y {{ image.packages | join(" ") }} && \
    dnf clean all

WORKDIR /build
{% include "labels.j2" %}
```

`projects/myproject.yaml`, the images and their packages:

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

`labels.j2` is part of ci-containers. With ci-containers checked out next to the
repository, this builds one of the images. It needs Python 3.12 or newer with PyYAML
and Jinja2, and Docker or Podman:

```
../ci-containers/generate build --name myproject-debian
```

The base images, the Dockerfiles and the packages are all in this repository, an
update of ci-containers doesn't change them. For VM disks, ci-containers also has
the scripts which install the packages.

The [examples](examples) have more to copy from: templates which also set the
locale and add tools built from source, openSUSE Tumbleweed and Alpine, cross
containers based on Ubuntu, and VM disks for KubeVirt.

ci-containers does the rest with GitHub workflows, which the repository calls:

- pull requests build all images, the main branch publishes them
- a release gives the tested images a version, without building them again
- signed attestations of where each image comes from, and what is in a container
- old builds are deleted, releases are kept

[linux-nvme/containers](https://github.com/linux-nvme/containers) has the images
of the Linux NVMe projects. To start with your own, see
[Adding a project](docs/adding-a-project.md).

## Try it

The [examples](examples) have all kinds of images. In ci-containers itself:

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
