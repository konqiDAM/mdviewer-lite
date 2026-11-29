"""Test package.

Imported before any test module, so the suite never picks up the developer's own
~/.config/md-viewer/config.json — the defaults are what gets tested.
"""

import os

os.environ["MDVIEWER_CONFIG"] = os.devnull
