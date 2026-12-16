"""The window, keyboard and clipboard helpers of the system the app runs on (same names everywhere)."""

import sys

IS_MAC = sys.platform == "darwin"
if IS_MAC:
    from mac_util import *  # noqa: F401,F403
else:
    from winutil import *  # noqa: F401,F403
