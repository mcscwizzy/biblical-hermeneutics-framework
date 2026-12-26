"""Helpers for browser test artifact filenames."""

from __future__ import annotations

import re


_UNSAFE_FILENAME_CHARACTERS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def artifact_stem(nodeid: str) -> str:
    """Turn a pytest node id into a cross-filesystem artifact filename stem.

    GitHub artifact uploads reject NTFS-invalid characters such as the colon in
    parametrized Scripture references. Keep readable node ids and replace those
    characters so failure screenshots and logs upload on every runner.
    """

    stem = str(nodeid or "").replace("::", "__")
    stem = _UNSAFE_FILENAME_CHARACTERS.sub("_", stem)
    return stem.strip(" .") or "test"
