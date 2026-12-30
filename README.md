<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner, SUSE LLC -->
<!-- Author: Daniel Wagner <dwagner@suse.de> -->

# ci-containers
Build, publish and release containers and VM disks for continuous integration
from simple package lists. A project keeps its lists in a repository of its own,
and calls the workflows of this one.

[linux-nvme/containers](https://github.com/linux-nvme/containers) is such a
repository, for the Linux NVMe projects. The [example](examples/projects/example)
has all kinds of images. To build one of it:

```
./generate --config examples/projects list
./generate --config examples/projects build --name example-fedora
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
