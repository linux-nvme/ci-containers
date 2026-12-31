<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Contributing

Bug reports, packages, distros and new projects are welcome. For a question or
an idea, open an [issue](https://github.com/linux-nvme/ci-containers/issues).

- **A package or an image:** change it in the repository of the project, for
  nvme-cli and nvmetcli this is
  [linux-nvme/containers](https://github.com/linux-nvme/containers).
- **A distro or a template:** ci-containers only has those of the
  [examples](examples), from which other repositories start. They have copies, so
  a fix here has to be made there as well. See
  [Add a distro](docs/configuration.md#add-a-distro).
- **How packages get into a VM disk:** the scripts in
  [scripts/containerdisks](scripts/containerdisks) are used by all repositories.
- **A new project:** follow [Adding a project](docs/adding-a-project.md).
- **The code of `generate`:** the setup and the checks are in
  [Building locally](docs/building.md#working-on-generate). Add a test for a
  change of the behavior.

## Pull requests

- Keep each commit to one logical change which works on its own, and explain in
  the message why it is needed.
- Sign off your commits with `git commit -s`. With it you agree to the
  [Developer Certificate of Origin](https://developercertificate.org).
- The pull request builds all images of the [examples](examples).
  The VM disks take about 20 minutes. They aren't booted, so say if you have tested that.

Report security vulnerabilities as described in [SECURITY.md](SECURITY.md), not
in an issue.
