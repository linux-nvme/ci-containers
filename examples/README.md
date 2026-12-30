<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Examples

A complete configuration to start with. Copy what you need into the repository of
your project, see [Adding a project](../docs/adding-a-project.md).

| | |
|---|---|
| [distros.yaml](distros.yaml) | The base images, VM images and cross toolchains |
| [templates/](templates) | The Dockerfile of each distro |
| [containerdisks/](containerdisks) | The script of each distro to install the packages into a VM disk |
| [bundles.yaml](bundles.yaml) | The packages [blktests-ci](https://github.com/linux-blktests/blktests-ci) needs in a VM |
| [projects/example/](projects/example) | A project with all kinds of images, and a tool which is built from source |

The pull requests of ci-containers build all of these images. They aren't
published.

To try it, in the top directory of ci-containers:

```
./generate --config examples list
./generate --config examples build --name example-alpine
```
