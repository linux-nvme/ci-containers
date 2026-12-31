<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner, SUSE LLC -->
<!-- Author: Daniel Wagner <dwagner@suse.de> -->

# ci-containers

Build, publish and release containers and VM disks for continuous integration
from simple package lists.

A project has a repository with the configuration of its images. This is a complete
one, for a container with Debian and one with Fedora. It has two files.

`distros.yaml`, the base images:

```yaml
version: 1

distros:
  debian:
    container: "debian:trixie-slim"
  fedora:
    container: "fedora:45"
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

With ci-containers checked out next to the repository, this builds one of the
images. It needs Python 3.12 or newer with PyYAML and Jinja2, and Docker or Podman:

```
../ci-containers/generate build --name myproject-debian
```

ci-containers has the Dockerfile templates for Debian, Fedora, openSUSE Tumbleweed
and Alpine. The repository can replace or extend them. This optional third file,
`templates/Dockerfile.debian.j2`, sets the time zone in the Debian container:

```dockerfile
{% extends "ci-containers/Dockerfile.debian.j2" %}
{% block env %}
{{ super() }}
ENV TZ=Europe/Berlin
{% endblock %}
```

The base images and the packages are in this repository, an update of ci-containers
doesn't change them. The repository also sets the version of ci-containers, so its
commit tells how an image was built.

For another version of a distro, add it to `distros.yaml` with
[`family: debian`](docs/configuration.md#several-versions-of-a-distro). It uses the
same package lists and template.

The [examples](examples) have more to copy from: tools built from source, cross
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
