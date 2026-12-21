# Copyright 2024 General Atomics
# Licensed under the Apache License, Version 2.0.

"""How an installed device's settings and tokens reach the programs that read it.

fdp exports every installed device's settings as ``FDP_DEV_<DEV>_<VAR>``,
gives only the default device the raw names, and caches each device's
`fdp login` token under ``~/.fdp``. fdp and toksearch both read these, and
fdp depends on toksearch, so the one definition lives here, below both.
Standard library only.
"""

import base64
import json
import re
import time
import warnings
from pathlib import Path

PREFIX = "FDP_DEV_"
TOKEN = "BEARER_TOKEN"
DEFAULT_VAR = "FDP_DEFAULT_DEVICE"

#: A token this close to expiry counts as expired: a read started with it
#: could outlive it.
MARGIN = 300


def env_prefix(device: str) -> str:
    """``FDP_DEV_<DEV>_`` for a device name: every character outside
    ``[A-Za-z0-9_]`` becomes ``_``, then the whole name is upper-cased.
    Names differing only in such characters share a prefix."""
    return PREFIX + re.sub(r"[^A-Za-z0-9_]", "_", device).upper() + "_"


def device_env(device: str, env) -> "dict[str, str]":
    """``{VAR: value}`` for every ``FDP_DEV_<DEV>_<VAR>`` key of *env*."""
    p = env_prefix(device)
    return {k[len(p):]: v for k, v in env.items()
            if k.startswith(p) and len(k) > len(p)}


def decode_exp(token) -> "int | None":
    """A JWT's ``exp`` claim (unix seconds), or None if *token* is not a
    decodable JWT or has no exp. No signature check."""
    try:
        payload = token.split(".")[1]
        padded = payload + "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
    except (IndexError, ValueError, TypeError, AttributeError):
        return None
    if not isinstance(claims, dict):
        return None
    exp = claims.get("exp")
    if isinstance(exp, bool) or not isinstance(exp, (int, float)):
        return None
    try:
        return int(exp)
    except (ValueError, OverflowError):
        return None


def token_unexpired(token, margin: int = MARGIN) -> bool:
    """True if *token* is a JWT valid for at least *margin* more seconds."""
    exp = decode_exp(token)
    return exp is not None and exp >= time.time() + margin


def expired_jwt(token, margin: int = MARGIN) -> bool:
    """True if *token* is a JWT that is expired or inside the margin.

    A token with no decodable exp returns False: it cannot be judged, so an
    opaque token someone exported is still used as given. (Deliberate:
    `stored_token` rejects opaque tokens from ``~/.fdp/token``.)
    """
    return decode_exp(token) is not None and not token_unexpired(token, margin)


def _read(path) -> "str | None":
    try:
        tok = Path(path).read_text().strip()
    except (OSError, UnicodeDecodeError):
        return None
    return tok or None


def stored_token(device: "str | None", home=None) -> "str | None":
    """The device's usable stored token, or None.

    The first unexpired of ``<home>/.fdp/cache/<device>.token`` (written by
    `fdp login`) and ``<home>/.fdp/token``. Never reads the environment.
    With *device* None only ``<home>/.fdp/token`` is checked.
    *home* defaults to ``Path.home()``.
    """
    if device is not None and (
            "/" in device or "\\" in device or device.startswith(".")):
        return None
    home = Path(home) if home is not None else Path.home()
    if device is not None:
        cached = _read(home / ".fdp" / "cache" / f"{device}.token")
        if cached and token_unexpired(cached):
            return cached
    legacy_path = home / ".fdp" / "token"
    legacy = _read(legacy_path)
    if legacy:
        if token_unexpired(legacy):
            return legacy
        warnings.warn(
            f"{legacy_path} exists but is expired or not a valid JWT; "
            "run `fdp login` to refresh.")
    return None
