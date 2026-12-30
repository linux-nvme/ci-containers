<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner, SUSE LLC -->
<!-- Author: Daniel Wagner <dwagner@suse.de> -->

# ci-containers
Pre-built containers and VM disks for continuous integration, published at
`ghcr.io/linux-nvme`. They are made for the Linux NVMe tooling, but any project
can add its own.

Use an image in a GitHub workflow:

```yaml
    container:
      image: ghcr.io/linux-nvme/debian:latest
```

Build one locally:

```
./generate list
./generate build --name nvmetcli-fedora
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
