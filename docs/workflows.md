<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Workflows

The GitHub workflows get their jobs from `./generate matrix`. A new image or
project needs no change here.

`build.yml` and `pr.yml` both call `images.yml`, which has the jobs to build the
images. Only `build.yml` publishes them.

## Stages

| Stage | Job | |
|---|---|---|
| 1 | `matrix` | Check the configuration and read the jobs from it |
| 2 | `staging` | Build the staging images, e.g. `muon-debian-staging` |
| 3 | `tools` | Build the tools in them, e.g. muon |
| 4 | `images_with_tools` | Build the images which use a tool, e.g. `debian` |

All other images, in the jobs `images` and `containerdisks`, start directly
after the first stage. When an image fails, the others are still built.

## Pull requests

`pr.yml` builds all images, but publishes nothing. It only runs when something
changes which affects the images. A successful build of a VM disk doesn't mean
that it boots, this isn't tested.

`check.yml` lints and tests `generate` and the shell scripts.

`docs.yml` builds this guide.

## Publishing

`build.yml` runs for each push to `main` and publishes all images as `next`. A
newer push waits until the running build is done. When there are several, only
the newest one is built.

Each image gets a signed attestation of the commit and the workflow it was built
with, and each container another one with the list of its packages. [Using the images](using.md#verify-where-an-image-comes-from) has the
command to check it.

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
attestation. After the
images have their tags, the workflow creates the git tag and the release on
GitHub, with the merged pull requests and the digests of the images.

If a release fails halfway, start it again with the same version, as long as
there is no newer build in `next`. All projects using `latest` get the new images
with their next CI run.

A git tag alone doesn't start a release.

## Cleanup

`registry.yml` runs every Sunday and deletes the builds which were never
released and are older than a week. Everything with the tag of a release, `next`
or `latest` is kept: binaries are built in these images, so it has to be possible
to look at the image later. The age and the tags can be changed in the
[configuration](configuration.md#registry).

Deleted versions are gone for good. After a change of these settings, start the
workflow by hand. It then only lists what it would delete, unless you turn off
`dry-run`.

An image which is removed from the configuration isn't cleaned up anymore.
Delete its package on GitHub.
