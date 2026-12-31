<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Workflows

A repository with a configuration has four short workflows. They call those of
ci-containers, which do the work:

| Workflow | Calls | |
|---|---|---|
| `pr.yml` | `images.yml` | Build the images of a pull request |
| `build.yml` | `images.yml` | Build the images of `main` and publish them |
| `release.yml` | `release.yml` | Release the published images |
| `cleanup.yml` | `registry.yml` | Delete old builds |

The jobs come from the configuration, through `./generate matrix`. A new image or
project needs no change of the workflows.

## Set up a repository

The configuration is at the top of the repository, for another directory set the
input `config` of the workflows.

The version of ci-containers is after the `@`. Use the same one in all four files.
A commit instead of a tag works as well.

`.github/workflows/build.yml` publishes the images as `next`:

```yaml
name: Build
on:
  push:
    branches: [main]
concurrency:
  group: build
  cancel-in-progress: false
permissions:
  contents: read
  packages: write
  id-token: write
  attestations: write
jobs:
  images:
    uses: linux-nvme/ci-containers/.github/workflows/images.yml@v2.0
    with:
      publish: true
```

`.github/workflows/pr.yml` builds them for a pull request:

```yaml
name: PR build
on: pull_request
permissions:
  contents: read
jobs:
  images:
    uses: linux-nvme/ci-containers/.github/workflows/images.yml@v2.0
    with:
      publish: false
```

`.github/workflows/release.yml` makes a [release](#release). The version, the git
tag and the release on GitHub are those of this repository:

```yaml
name: Release
on:
  workflow_dispatch:
    inputs:
      version:
        description: Version, e.g. v2.0
        required: true
      dry-run:
        type: boolean
        default: true
permissions:
  contents: write
  packages: write
  attestations: read
jobs:
  release:
    uses: linux-nvme/ci-containers/.github/workflows/release.yml@v2.0
    with:
      version: ${{ inputs.version }}
      dry-run: ${{ inputs.dry-run }}
```

`.github/workflows/cleanup.yml` deletes [old builds](#cleanup):

```yaml
name: Cleanup
on:
  schedule:
    - cron: "0 0 * * 0"
  workflow_dispatch:
    inputs:
      dry-run:
        type: boolean
        default: true
permissions:
  contents: read
  packages: write
jobs:
  cleanup:
    uses: linux-nvme/ci-containers/.github/workflows/registry.yml@v2.0
    with:
      dry-run: ${{ inputs.dry-run || false }}
```

Dependabot opens a pull request for a new version of ci-containers, which also
builds the images with it. The group updates all files together,
`.github/dependabot.yml`:

```yaml
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule:
      interval: weekly
    groups:
      ci-containers:
        patterns: ["linux-nvme/ci-containers*"]
```

## Stages

| Stage | Job | |
|---|---|---|
| 1 | `matrix` | Check the configuration and read the jobs from it |
| 2 | `staging` | Build the staging images, e.g. `nvme-cli-muon-debian-staging` |
| 3 | `tools` | Build the tools in them, e.g. muon |
| 4 | `images_with_tools` | Build the images which use a tool, e.g. `nvme-cli-debian` |
| 5 | `disks` | Create the VM disks |
| 6 | `containerdisks` | Pack each disk into its image, e.g. `nvmetcli-fedora-containerdisk` |

All other containers, in the job `images`, start directly after the first stage.
When an image fails, the others are still built, except for the VM disks: these only
start when all containers are built, see [Security](#security).

## Security

Whoever can change an image can change what is built in it. The workflows are made
to limit this to what a review can see:

- Pull requests run with a token which can only read, and publish nothing.
- Only the jobs which publish an image can push and sign. The tools and the VM disks
  are created in jobs without these permissions.
- The packages of a VM disk run their install scripts as root on the runner. This
  only starts when all containers are built, so it can't change what they are built
  from. The next job only packs the disk and doesn't run anything from it. A
  manipulated package can still change the VM disks of the same build.
- The jobs don't use the cache of GitHub, as any of them could change it.
- The configuration can only have the characters it needs, see
  [Configuration](configuration.md#projects). All actions are pinned to a commit.
- Each image has a signed attestation, and a release checks it.

Some things are up to the repository:

- Protect `main` and the tags `v*`, and review each change, also those of
  Dependabot.
- Pin the sources a tool is built from to a commit, and ci-containers to a version.
- The packages and base images are trusted: a manipulated one ends up in the images
  which have it.

## Pull requests

`pr.yml` builds all images, but publishes nothing. A successful build of a VM
disk doesn't mean that it boots, this isn't tested.

## Publishing

`build.yml` runs for each push to `main` and publishes all images as `next`. A
newer push waits until the running build is done. When there are several, only
the newest one is built.

Each image gets a signed attestation of the commit and the workflow it was built
with, and each container another one with the list of its packages.
[Using the images](using.md#verify-where-an-image-comes-from) has the command to
check it.

## Release

A release doesn't build anything. It gives the images in `next` the additional
tags, e.g. `v2.0` and `latest`, so `latest` has exactly the images which were
tested as `next`.

1. Check that the images in `next` work, and that the last run of `build.yml` is
   done.
2. Start the workflow *Release* on `main` with the version, e.g. `v2.0`. It only
   checks the images, unless you turn off `dry-run`.
3. Start it again without `dry-run`.

`release.yml` runs `./generate release`. This looks up all images first and stops
if one is missing, wasn't built from the commit which is released or has no valid
attestation. After the images have their tags, the workflow creates the git tag and
the release on GitHub, with the merged pull requests, the digests of the images
and the version of ci-containers.

If a release fails halfway, start it again with the same version, as long as
there is no newer build in `next`. All projects using `latest` get the new images
with their next CI run.

A git tag alone doesn't start a release.

## Cleanup

`cleanup.yml` runs every Sunday and deletes the builds which were never
released and are older than a week. Everything with the tag of a release, `next`
or `latest` is kept: binaries are built in these images, so it has to be possible
to look at the image later. The age can be changed in the
[configuration](configuration.md#registry).

Deleted versions are gone for good. After a change of the age, start the
workflow by hand. It then only lists what it would delete, unless you turn off
`dry-run`.

An image which is removed from the configuration isn't cleaned up anymore. Its
releases stay available.

## ci-containers itself

ci-containers publishes no images. Its pull requests build the
[examples](https://github.com/linux-nvme/ci-containers/tree/main/examples), which
have an image for each distro, kind and architecture. `check.yml` lints and tests
`generate` and the shell scripts, `docs.yml` builds this guide.

A release is only a git tag with a release on GitHub. The other repositories use it
once they update the version in their workflows. It has the workflows,
`generate`, the templates and the scripts for the VM disks, but not the base images
and packages of their images.
