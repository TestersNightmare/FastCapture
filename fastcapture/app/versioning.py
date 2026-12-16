"""Validate the numeric version shared by Windows resources and releases."""
import re


def version_parts(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v?(0|[1-9][0-9]{0,4})(\.(0|[1-9][0-9]{0,4})){2}", tag):
        raise ValueError(f"版本号应为三个数字段，例如 1.0.5，收到 {tag!r}")
    parts = tuple(map(int, tag.removeprefix("v").split(".")))
    if max(parts) > 65535:
        raise ValueError("版本号的每一段必须在 0 到 65535 之间")
    return parts
