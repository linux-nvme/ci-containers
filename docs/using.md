<!-- SPDX-License-Identifier: GPL-2.0-only -->
<!-- Copyright (C) 2026 Daniel Wagner -->
<!-- Author: Daniel Wagner <wagi@monom.org> -->
# Using the images

The images are public, no login is needed to pull them. All of them are for
amd64. The examples are the images of
[linux-nvme/containers](https://github.com/linux-nvme/containers).

## Tags

| Tag | Updated | Use it |
|---|---|---|
| `latest` | with each release of the images | for the CI of a project |
| `next` | with each change on the `main` branch | to test a change before its release |
| `v2.0`, ... | never | to always get the same image, or see which release one is from |

A change, for example a new package, is first only in `next`. It gets into
`latest` with the next [release](workflows.md#release).

The images of a release are kept. A version of `next` which didn't get into a
release is deleted after a week.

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
      image: ghcr.io/linux-nvme/containers/nvme-cli-${{ matrix.distro }}:latest
    steps:
      - uses: actions/checkout@v6
      - name: Mark the repository as safe for git
        run: git config --global --add safe.directory "$GITHUB_WORKSPACE"
      - run: scripts/build.sh
```

The job runs as root, but the checkout belongs to another user. Without
`safe.directory`, git refuses to work in it.

## Verify where an image comes from

Each image has a signed attestation, which says from which commit and by which
workflow it was built. Check it with the [GitHub
CLI](https://cli.github.com):

```
gh attestation verify oci://ghcr.io/linux-nvme/containers/nvme-cli-debian:latest \
    --repo linux-nvme/containers \
    --signer-workflow linux-nvme/ci-containers/.github/workflows/images.yml \
    --source-ref refs/heads/main
```

`--repo` is the repository with the configuration of the images. The signer is ci-containers,
which has the workflow.

The containers also have a signed list of their packages with the exact versions
(SBOM, in the SPDX format). This prints it:

```
gh attestation verify oci://ghcr.io/linux-nvme/containers/nvme-cli-debian:latest \
    --repo linux-nvme/containers \
    --predicate-type https://spdx.dev/Document/v2.3 \
    --format json --jq '.[0].verificationResult.statement.predicate.packages[]
        | "\(.name) \(.versionInfo)"'
```

Programs built from source, such as muon, aren't in the list. Their commits
are in the build script, in the commit of the image. The VM disks have no list.

A tag can point to another image a moment later. To build something which is
released, look up the digest once, verify it and use the same one for the build,
`ghcr.io/linux-nvme/containers/nvme-cli-debian@sha256:...`. Then the digest also
tells later which image was used, and with it the packages.

## Cross containers

The `*-ubuntu-cross-<arch>` images have a cross toolchain, and the libraries of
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
            ghcr.io/linux-nvme/containers/nvme-cli-ubuntu-cross-s390x:latest \
            scripts/build.sh
```

## On your machine

To reproduce a CI failure, run the same image in your source tree:

```
docker run --rm -it -v "$PWD:/build" -w /build \
    ghcr.io/linux-nvme/containers/nvme-cli-debian:latest bash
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
      image: ghcr.io/linux-nvme/containers/nvmetcli-fedora-containerdisk:latest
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
          container_disk_image: ghcr.io/linux-nvme/containers/nvmetcli-fedora-containerdisk:latest
          run_cmds: |
            sudo modprobe nvmet
```

To get the qcow2 file, for example for QEMU, copy it out of the image. The
image has no command, so `docker create` needs a dummy one:

```
docker create --name disk ghcr.io/linux-nvme/containers/nvmetcli-fedora-containerdisk:latest none
docker cp disk:/disk/. .
docker rm disk
```
