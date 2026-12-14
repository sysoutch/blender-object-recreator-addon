"""Add-on preferences (Edit > Preferences > Add-ons > Object Recreator)."""

import bpy
from bpy.props import BoolProperty, StringProperty

from . import constants

ADDON_ID = __package__


class ObjectRecreatorPreferences(bpy.types.AddonPreferences):
    bl_idname = ADDON_ID

    default_directory: StringProperty(
        name="Default Folder", subtype="DIR_PATH", default="",
        description="Folder the export file browser opens in. Empty: next to the .blend file")
    filename_pattern: StringProperty(
        name="File Name", default=constants.DEFAULT_FILENAME,
        description="Default script name. {name} is replaced by the active object or .blend name")
    show_text_editor: BoolProperty(
        name="Show Text Block", default=True,
        description="After 'To Text Block', show the script in an open Text Editor")
    console_warnings: BoolProperty(
        name="Print Warnings", default=True,
        description="Print every export warning to the system console")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "default_directory")
        layout.prop(self, "filename_pattern")
        layout.prop(self, "show_text_editor")
        layout.prop(self, "console_warnings")
        row = layout.row()
        row.operator("wm.url_open", text="URage", icon="URL").url = constants.WEBSITE


def get(context=None):
    context = context or bpy.context
    addon = context.preferences.addons.get(ADDON_ID)
    return addon.preferences if addon is not None else None


def register():
    bpy.utils.register_class(ObjectRecreatorPreferences)


def unregister():
    bpy.utils.unregister_class(ObjectRecreatorPreferences)
