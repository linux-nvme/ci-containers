# SPDX-License-Identifier: GPL-2.0-only
#
# Copyright (C) 2026 Daniel Wagner
#
# Author: Daniel Wagner <wagi@monom.org>
"""Checks for the types of the values in the config.

A check gets a value and its place in the config, and raises an error which
names the place if the value is wrong.
"""

import re
from collections.abc import Callable
from typing import Any

from .errors import Error

type Check = Callable[[str, Any], None]


def text(where: str, value: Any) -> None:
    """A string. YAML reads e.g. 1.0 or yes as something else."""
    if isinstance(value, bool | int | float):
        raise Error(f"{where}: has to be a string, put quotes around the value")
    if not isinstance(value, str):
        raise _wrong_type(where, "a string", value)


def matching(pattern: str, expected: str) -> Check:
    """A string which matches the pattern as a whole."""

    def check_match(where: str, value: Any) -> None:
        text(where, value)
        if not re.fullmatch(pattern, value):
            raise Error(f"{where}: has to be {expected}, but is {value!r}")

    return check_match


def list_of(check: Check) -> Check:
    """A list, `check` is for its items."""

    def check_list(where: str, value: Any) -> None:
        if not isinstance(value, list):
            raise _wrong_type(where, "a list", value)
        for number, item in enumerate(value, 1):
            check(f"{where}, entry {number}", item)

    return check_list


def dict_of(check: Check, key_check: Check = text) -> Check:
    """A mapping with any keys, `check` is for its values."""

    def check_dict(where: str, value: Any) -> None:
        for key, item in _items(where, value):
            key_check(f"{where}, key {key}", key)
            check(f"{where}, {key}", item)

    return check_dict


def record(required: dict[str, Check], optional: dict[str, Check]) -> Check:
    """A mapping with known keys, each has its own check."""
    checks = required | optional

    def check_record(where: str, value: Any) -> None:
        items = _items(where, value)
        for key, _ in items:
            if key not in checks:
                raise Error(f"{where}: unknown key '{key}'")
        for key in required:
            if key not in value:
                raise Error(f"{where}: '{key}' is missing")
        for key, item in items:
            checks[key](f"{where}, {key}", item)

    return check_record


def _items(where: str, value: Any) -> list[tuple[str, Any]]:
    if not isinstance(value, dict):
        raise _wrong_type(where, "a mapping", value)
    for key in value:
        text(f"{where}, key {key}", key)
    return list(value.items())


def _wrong_type(where: str, expected: str, value: Any) -> Error:
    names = {dict: "a mapping", list: "a list", type(None): "empty"}
    found = names.get(type(value), f"'{value}'")
    return Error(f"{where}: has to be {expected}, but is {found}")
