<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# ci-containers

ci-containers builds container images and VM disks for continuous integration
and publishes them at `ghcr.io/linux-nvme`. A CI job which uses them has its
compiler, libraries and tools ready and doesn't install packages on every run.

The images are made for the Linux NVMe tooling, but any project can
[add its own](adding-a-project.md) with a single configuration file.

Use a published image in a GitHub workflow:

```yaml
jobs:
  build:
    runs-on: ubuntu-latest
    container:
      image: ghcr.io/linux-nvme/debian:latest
    steps:
      - uses: actions/checkout@v6
      - run: meson setup .build && meson compile -C .build
```

The project is developed at <https://github.com/linux-nvme/ci-containers>.

```{toctree}
:caption: Using the images
:maxdepth: 1

using
images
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
