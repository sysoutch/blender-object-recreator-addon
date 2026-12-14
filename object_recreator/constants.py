"""Names and numbers shared by the whole add-on."""

ADDON_NAME = "Object Recreator"
AUTHOR = "URage"
VERSION = (1, 0, 0)
WEBSITE = "https://urage.net"

# Operator id prefix (bpy.ops.object_recreator.*) and sidebar tab.
OPERATOR_PREFIX = "object_recreator"
SIDEBAR_CATEGORY = "Recreator"

DEFAULT_FILENAME = "recreate_{name}.py"
DEFAULT_TEXT_NAME = "recreate_{name}.py"
# Size above which the panel warns that copying to the clipboard may be slow.
CLIPBOARD_WARN_BYTES = 8 * 1024 * 1024
# Warnings shown in the panel after an export (the rest go to the console).
MAX_PANEL_WARNINGS = 6


def version_string():
    return ".".join(str(part) for part in VERSION)
