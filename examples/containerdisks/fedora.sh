#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (c) 2026 Western Digital Corporation or its affiliates.
#
# Author: Dennis Maisenbacher <dennis.maisenbacher@wdc.com>
#
# Install the packages given as arguments, runs in a chroot of the VM disk.

set -euo pipefail

dnf -y install "$@"

# Fedora boots SELinux enforcing, but the tools we inject offline end up
# unlabelled: dnf under the guestmount chroot cannot apply SELinux file
# contexts, and an offline relabel is not possible on the CI runner either. Set
# SELinux permissive so the VM boots (denials are logged, not enforced).
if [ -f /etc/selinux/config ]; then
    sed -i 's/^SELINUX=.*/SELINUX=permissive/' /etc/selinux/config
fi
