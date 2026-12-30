#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (c) 2026 Western Digital Corporation or its affiliates.
#
# Author: Dennis Maisenbacher <dennis.maisenbacher@wdc.com>
#
# Install the packages given as arguments, runs in a chroot of the VM disk.

set -euo pipefail

# --force-unsafe-io skips dpkg's per-file fsync (needless durability that is
# very slow over the guestmount FUSE); APT::Sandbox::User=root avoids apt
# trying to drop to the _apt user, which cannot read the root-only FUSE mount.
# Neither changes which packages get installed.
export DEBIAN_FRONTEND=noninteractive
apt_opts=(-q -y -o APT::Sandbox::User=root
          -o Dpkg::Options::=--force-confnew
          -o Dpkg::Options::=--force-unsafe-io)
apt-get "${apt_opts[@]}" update
apt-get "${apt_opts[@]}" install "$@"
