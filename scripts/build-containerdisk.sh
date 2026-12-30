#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (c) 2026 Western Digital Corporation or its affiliates.
#
# Author: Dennis Maisenbacher <dennis.maisenbacher@wdc.com>
#
# Build the customized containerDisk qcow2: extract the base cloud image out of
# its KubeVirt containerDisk and install the packages. `./generate prepare`
# calls this with the values from config/, and the Dockerfile next to the
# output then packages it as a scratch containerDisk. What differs between the
# distros is in the install script, see config/containerdisks.
#
# The tools are injected by mounting the guest filesystem with libguestfs
# (guestmount, which needs no network) and running the guest's own package
# manager in a chroot that borrows the *host's* network. We deliberately do
# NOT use `virt-customize --install`: on hosted CI runners the libguestfs
# appliance never gets working networking.
#
# Needs guestmount (libguestfs) and runs mount/chroot/guestmount under sudo:
# guestmount as root can read the mode-0600 host kernel and use /dev/kvm. The
# container runtime can be overridden, e.g. DOCKER="sudo docker".

set -euo pipefail

usage="usage: build-containerdisk.sh [--grow <partition> <size>] <base image> <install script> <output.qcow2> <package>..."
grow_partition=""
grow_size=""
if [ "${1-}" = "--grow" ]; then
    grow_partition="${2:?$usage}"
    grow_size="$(numfmt --from=iec "${3:?$usage}")"
    shift 3
fi
base_image="${1:?$usage}"
install_name="${2:?$usage}"
qcow="${3:?$usage}"
shift 3
DOCKER="${DOCKER:-docker}"

libguestfs_env=()
for _v in LIBGUESTFS_BACKEND LIBGUESTFS_HV LIBGUESTFS_DEBUG LIBGUESTFS_TRACE; do
    if [ -n "${!_v-}" ]; then
        libguestfs_env+=("${_v}=${!_v}")
    fi
done
sudo_guestfs() { sudo env "${libguestfs_env[@]}" "$@"; }

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo_root"
install_script="$(cat "$install_name")"

builddir="$(dirname "$qcow")"
workdir="${builddir}/.extract"
mnt="$(mktemp -d)"
guestmount_pid="${workdir}/guestmount.pid"

# Extract the bootable qcow2 from the base containerDisk. It is a scratch image
# holding the disk in /disk, so give `docker create` a dummy command (the
# container is never started).
rm -rf "$workdir"
mkdir -p "$workdir"
echo "Extracting base disk from ${base_image} ..."
cid="$($DOCKER create "$base_image" "extract")"
$DOCKER cp "${cid}:/disk/." "$workdir/"
$DOCKER rm "$cid" >/dev/null

src="$(find "$workdir" -maxdepth 1 -type f | head -n1)"
if [ -z "$src" ]; then
    echo "error: no disk image found in ${base_image}:/disk" >&2
    exit 1
fi

if [ -n "$grow_partition" ]; then
    disk_bytes="$(sudo qemu-img info --output=json "$src" |
        python3 -c 'import json, sys; print(json.load(sys.stdin)["virtual-size"])')"
    bigger="${workdir}/bigger.qcow2"
    qemu-img create -f qcow2 "$bigger" "$((disk_bytes + grow_size))"
    sudo_guestfs virt-resize --unknown-filesystems error \
        --expand "$grow_partition" "$src" "$bigger"
    src="$bigger"
fi

# A bind/pseudo mount can momentarily report "busy" right after the chroot
# exits. Retry a few times and fall back to a lazy unmount so cleanup never
# aborts the build.
umount_retry() {
    local target="$1"
    for _ in 1 2 3; do
        sudo umount "$target" 2>/dev/null && return 0
        sleep 1
    done
    sudo umount -l "$target" 2>/dev/null || true
}

# Tear down the guest mount and wait for the image to be released.
#
# guestunmount only detaches the FUSE mountpoint: the guestmount worker process
# behind it is still flushing writes and keeps the qcow2 open (and qemu-locked)
# for a while afterwards. Touching the image before that process is gone hands
# out a half-finalized disk and makes qemu-img fail to take its lock, so wait
# for the pid guestmount recorded. See "Race conditions possible when shutting
# down the connection" in guestmount(1).
unmount_guest() {
    local pid timeout=120
    pid="$(sudo cat "$guestmount_pid" 2>/dev/null)"

    for d in dev proc sys; do
        umount_retry "$mnt/$d"
    done
    for _ in 1 2 3 4 5; do
        sudo_guestfs guestunmount "$mnt" && break
        sleep 1
    done
    mounted=0

    if [ -z "$pid" ]; then
        echo "error: guestmount wrote no pid file; cannot tell when ${src} is released" >&2
        return 1
    fi
    # The worker runs as root, so an unprivileged signal check against it fails
    # with EPERM and would look like the process had already exited.
    while sudo kill -0 "$pid" 2>/dev/null; do
        if [ "$timeout" -eq 0 ]; then
            echo "error: guestmount (pid ${pid}) still holds ${src} after waiting" >&2
            return 1
        fi
        sleep 1
        timeout=$((timeout - 1))
    done
}

mounted=0
cleanup() {
    set +e
    if [ "$mounted" = 1 ]; then
        unmount_guest
    fi
    rmdir "$mnt" 2>/dev/null
}
trap cleanup EXIT

echo "Installing with ${install_name}: $*"
sudo_guestfs guestmount -a "$src" -i --rw --pid-file "$guestmount_pid" "$mnt"
mounted=1
sudo mount --bind /dev "$mnt/dev"
sudo mount -t proc proc "$mnt/proc"
sudo mount -t sysfs sys "$mnt/sys"

if sudo test -e "$mnt/etc/resolv.conf" || sudo test -L "$mnt/etc/resolv.conf"; then
    sudo mv "$mnt/etc/resolv.conf" "$mnt/etc/resolv.conf.ci-orig"
fi
if [ -e /run/systemd/resolve/resolv.conf ]; then
    sudo cp --remove-destination /run/systemd/resolve/resolv.conf "$mnt/etc/resolv.conf"
else
    sudo cp --remove-destination /etc/resolv.conf "$mnt/etc/resolv.conf"
fi

# Passed as an argument, so the package manager can't read it from stdin.
sudo chroot "$mnt" /bin/bash -c "$install_script" "$install_name" "$@"

sudo rm -f "$mnt/etc/resolv.conf"
if sudo test -e "$mnt/etc/resolv.conf.ci-orig" || sudo test -L "$mnt/etc/resolv.conf.ci-orig"; then
    sudo mv "$mnt/etc/resolv.conf.ci-orig" "$mnt/etc/resolv.conf"
fi

unmount_guest

mkdir -p "$builddir"
sudo mv -f "$src" "$qcow"
sudo chown "$(id -u):$(id -g)" "$qcow"
sudo rm -rf "$workdir"
echo "Created ${qcow}"
