"""Verify the patched source while PyPI lacks a fixed release."""

import json
from importlib.metadata import distribution

from PIL import Image


def test_pillow_security_build() -> None:
    package = distribution("pillow")
    assert Image.__version__ == package.version == "13.1.0.dev0"
    origin = json.loads(package.read_text("direct_url.json") or "{}")
    assert origin["archive_info"]["hashes"]["sha256"] == (
        "df52016021bf423b62e56a09d5feb303d3ff429c320df4b2dbe7dff6bff25e05"
    )
