# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""The errors which are reported to the user without a traceback."""


class Error(Exception):
    """Something is wrong with the config, the options or the environment."""
