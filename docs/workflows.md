<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Workflows

The GitHub workflows get their jobs from `./generate matrix`. A new image or
project needs no change here.

## Stages

| Stage | Job | |
|---|---|---|
| 1 | `matrix` or `render` | Read the configuration |
| 2 | `tool_images` | Build the images for building the tools, e.g. `debian.staging` |
| 3 | `tools` | Build the tools in them, e.g. muon |
| 4 | `images_with_tool` | Build the images which use a tool, e.g. `debian` |

All other images, in the jobs `images` and `containerdisks`, start directly
after the first stage. When an image fails, the others are still built.

## Pull requests

`pr.yml` builds all images, but publishes nothing. It only runs when something
changes which affects the images. A successful build of a VM disk doesn't mean
that it boots, this isn't tested.

`docs.yml` builds this guide.

## Publishing

`build.yml` runs for each push to `main` and publishes all images as `next`. A
newer push cancels a build which is still running.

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

`registry.yml` runs every Sunday and deletes old versions from the registry:
those which are older than `cut_off` and have none of the `keep_tags` in
`config/registry.yaml`. This includes the versions of old releases. Images with
`cleanup: false` are left alone.

Deleted versions are gone for good. After a change of these settings, start the
workflow by hand. It then only lists what it would delete, unless you turn off
`dry-run`.

An image which is removed from the configuration isn't cleaned up anymore.
Delete its package on GitHub.
