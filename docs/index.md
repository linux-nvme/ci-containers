<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# ci-containers

ci-containers builds container images and VM disks for continuous integration
and publishes them. A CI job which uses them has its compiler, libraries and
tools ready and doesn't install packages on every run.

A project has the configuration of its images in a repository of its own, which
calls the workflows of ci-containers. [Adding a project](adding-a-project.md) shows how to
set it up. The examples in this guide are the images of the Linux NVMe projects,
from [linux-nvme/containers](https://github.com/linux-nvme/containers).

Use a published image in a GitHub workflow:

```yaml
jobs:
  build:
    runs-on: ubuntu-latest
    container:
      image: ghcr.io/linux-nvme/containers/nvme-cli-debian:latest
    steps:
      - uses: actions/checkout@v6
      - run: meson setup .build && meson compile -C .build
```

The project is developed at <https://github.com/linux-nvme/ci-containers>.

```{toctree}
:caption: Using the images
:maxdepth: 1

using
```

```{toctree}
:caption: Adding images
:maxdepth: 1

adding-a-project
configuration
building
```

```{toctree}
:caption: Maintaining
:maxdepth: 1

workflows
Reporting security issues <https://github.com/linux-nvme/ci-containers/blob/main/SECURITY.md>
```
