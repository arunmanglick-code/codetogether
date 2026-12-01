"""Shim that replaces the blocked ormsgpack DLL with a pure-Python msgpack fallback.

Windows Application Control blocks ormsgpack's Rust-compiled .pyd file.
This module provides the ormsgpack API surface used by langgraph's checkpoint
serializer, backed by the pure-Python msgpack package.

Loaded via conftest.py before any langgraph import.
"""
from __future__ import annotations

import struct
from typing import Any

import msgpack

# --- Option flags (ormsgpack uses these as bitmask ints) ---
OPT_NON_STR_KEYS = 1 << 0
OPT_PASSTHROUGH_DATACLASS = 1 << 1
OPT_PASSTHROUGH_DATETIME = 1 << 2
OPT_PASSTHROUGH_ENUM = 1 << 3
OPT_PASSTHROUGH_UUID = 1 << 4
OPT_REPLACE_SURROGATES = 1 << 5


class MsgpackEncodeError(Exception):
    pass


class Ext:
    def __init__(self, code: int, data: bytes) -> None:
        self.code = code
        self.data = data


def _ext_hook(code: int, data: bytes) -> Ext:
    return Ext(code, data)


def packb(
    data: Any,
    *,
    default: Any = None,
    option: int | None = None,
) -> bytes:
    try:
        return msgpack.packb(
            data,
            default=default,
            use_bin_type=True,
            strict_types=False,
        )
    except (TypeError, OverflowError, ValueError) as exc:
        raise MsgpackEncodeError(str(exc)) from exc


def unpackb(
    data: bytes,
    *,
    ext_hook: Any = None,
    option: int | None = None,
) -> Any:
    return msgpack.unpackb(
        data,
        raw=False,
        ext_hook=ext_hook or _ext_hook,
        strict_map_key=False,
    )
