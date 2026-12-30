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
with. [Using the images](using.md#verify-where-an-image-comes-from) has the
command to check it.

## Release

A release is a git tag with a dot in its name, e.g. `v1.41`:

```
git tag v1.41
git push origin v1.41
```

This builds all images again and publishes them as `next`, `v1.41` and
`latest`. Check that the images in `next` work before. All projects using
`latest` get the new images with their next CI run.

## Cleanup

`registry.yml` runs every Sunday and deletes the versions of the images which
are older than a week. Only those with a tag which moves, `next` and `latest`,
are kept. So the versions of old releases are deleted too. The age and the tags
can be changed in the [configuration](configuration.md#registry).

Deleted versions are gone for good. After a change of these settings, start the
workflow by hand. It then only lists what it would delete, unless you turn off
`dry-run`.

An image which is removed from the configuration isn't cleaned up anymore.
Delete its package on GitHub.
