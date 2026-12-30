<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Using the images

The images are public, no login is needed to pull them. All of them are for
amd64. [Images](images.md) lists them with their packages.

## Tags

| Tag | Updated | Use it |
|---|---|---|
| `latest` | with each release of ci-containers | for the CI of a project |
| `next` | with each change on the `main` branch | to test a change before its release |
| `v1.40`, ... | never | to see which release an image is from |

A change, for example a new package, is first only in `next`. It gets into
`latest` with the next [release](workflows.md#release).

```{warning}
Don't rely on the tag of a release. For most images the [weekly
cleanup](workflows.md#cleanup) deletes the versions of old releases.
```

The images for building tools, such as `debian.staging`, are internal. They
have the tags `next` and `main`.

## In a GitHub workflow

Run the job in the container:

```yaml
jobs:
  build:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        distro: [debian, fedora, tumbleweed]
    container:
      image: ghcr.io/linux-nvme/${{ matrix.distro }}:latest
    steps:
      - uses: actions/checkout@v6
      - name: Mark the repository as safe for git
        run: git config --global --add safe.directory "$GITHUB_WORKSPACE"
      - run: scripts/build.sh
```

The job runs as root, but the checkout belongs to another user. Without
`safe.directory`, git refuses to work in it.

## Cross containers

The `ubuntu-cross-<arch>` images have a cross toolchain, and the libraries of
the target architecture. They run on amd64. Except for i386, which runs
natively, they also have `qemu-user-static` to run the binaries. Start them
with `docker run`, so that the emulation can be set up on the host before:

```yaml
    steps:
      - uses: actions/checkout@v6
      - uses: docker/setup-qemu-action@v4
      - run: |
          docker run --rm --platform linux/amd64 \
            -v "${{ github.workspace }}:/build" -w /build \
            ghcr.io/linux-nvme/ubuntu-cross-s390x:latest \
            scripts/build.sh
```

## On your machine

To reproduce a CI failure, run the same image in your source tree:

```
docker run --rm -it -v "$PWD:/build" -w /build ghcr.io/linux-nvme/debian:latest bash
```

With Podman on a system with SELinux, use `-v "$PWD:/build:Z"`.

## VM disks

A test which needs its own kernel or root on a real system can't run in a
container. For these there are the `*-containerdisk` images. They contain no
root filesystem, only a bootable disk in `/disk`, the format
[KubeVirt](https://kubevirt.io/user-guide/storage/disks_and_volumes/#containerdisk)
uses.

In a VM of KubeVirt:

```yaml
volumes:
  - name: root
    containerDisk:
      image: ghcr.io/linux-nvme/nvmetcli-fedora-containerdisk:latest
```

nvmetcli runs its tests this way, with the `kubevirt-action` of
[blktests-ci](https://github.com/linux-blktests/blktests-ci). It needs a
runner in a cluster with KubeVirt:

```yaml
      - uses: actions/checkout@v6
        with:
          repository: linux-blktests/blktests-ci
      - uses: ./.github/actions/kubevirt-action
        with:
          container_disk_image: ghcr.io/linux-nvme/nvmetcli-fedora-containerdisk:latest
          run_cmds: |
            sudo modprobe nvmet
```

To get the qcow2 file, for example for QEMU, copy it out of the image. The
image has no command, so `docker create` needs a dummy one:

```
docker create --name disk ghcr.io/linux-nvme/nvmetcli-fedora-containerdisk:latest none
docker cp disk:/disk/. .
docker rm disk
```
