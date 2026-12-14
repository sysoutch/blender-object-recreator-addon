"""Sidebar panel, menu entries and the option layout shared with the file browser."""

import os

import bpy
from bpy.app.translations import pgettext_iface as iface_

from . import constants

OP = constants.OPERATOR_PREFIX + "."
# Items of the result summary ("18 objects", "6 meshes"...) per panel line.
RESULT_PARTS_PER_LINE = 2

OBJECT_OPTIONS = ("include_dependencies", "include_children", "collections", "parenting",
                  "constraints", "animation", "custom_properties", "visibility", "convert_unsupported")
MESH_OPTIONS = ("sharp_edges", "smooth_shading", "seams", "creases", "uv_maps", "color_attributes",
                "custom_normals", "vertex_groups", "shape_keys", "generic_attributes")


def _scope_count(context, settings):
    scope = settings.scope
    if scope == "SELECTED":
        return len(context.selected_objects)
    if scope == "VISIBLE":
        return sum(1 for obj in context.view_layer.objects if obj.visible_get())
    if scope == "COLLECTION":
        collection = context.collection or context.scene.collection
        return len(collection.all_objects)
    return len(context.scene.objects)


# ---- option sections -----------------------------------------------------------------

def draw_scope(layout, context, settings):
    layout.prop(settings, "scope")
    count = _scope_count(context, settings)
    row = layout.row()
    row.alert = count == 0
    text = iface_("%d object(s) in scope") % count if count else iface_("Nothing to export")
    row.label(text=text, icon="OBJECT_DATA")


def draw_objects(layout, settings):
    column = layout.column(heading="Keep")
    column.prop(settings, "modifiers")
    sub = column.row()
    sub.active = settings.modifiers
    sub.separator(factor=2.0)
    sub.prop(settings, "apply_modifiers")
    grid = layout.grid_flow(row_major=True, columns=0, even_columns=True, align=False)
    for name in OBJECT_OPTIONS:
        grid.prop(settings, name)


def draw_mesh(layout, settings):
    grid = layout.grid_flow(row_major=True, columns=0, even_columns=True, align=False)
    for name in MESH_OPTIONS:
        grid.prop(settings, name)


def draw_shading(layout, settings):
    row = layout.row()
    row.prop(settings, "materials")
    row.prop(settings, "world")
    column = layout.column()
    column.active = settings.materials or settings.world
    column.prop(settings, "node_trees")
    column.prop(settings, "images", text="Images")


def draw_script(layout, settings):
    column = layout.column()
    column.use_property_split = True
    column.use_property_decorate = False
    column.prop(settings, "encoding")
    column.prop(settings, "skip_defaults")
    sub = column.column()
    sub.prop(settings, "float_precision")
    column.prop(settings, "collection_mode")
    if settings.collection_mode == "NEW":
        column.prop(settings, "new_collection_name")
    column.prop(settings, "select_result")
    row = column.row()
    row.alert = settings.clear_scene
    row.prop(settings, "clear_scene", icon="ERROR" if settings.clear_scene else "NONE")
    column.prop(settings, "header_comment")


# (section id, label, icon, draw function) shared by the sidebar subpanels
# and the collapsible panels of the export file browser.
SECTIONS = (
    ("objects", "Objects", "OBJECT_DATA", draw_objects),
    ("mesh", "Mesh Data", "MESH_DATA", draw_mesh),
    ("shading", "Materials", "MATERIAL", draw_shading),
    ("script", "Script", "SCRIPT", draw_script),
)


def draw_export_options(layout, context, in_file_browser=False):
    """Options inside the export file browser, as collapsible panels."""
    settings = context.scene.object_recreator
    draw_scope(layout, context, settings)
    for section_id, label, icon, draw in SECTIONS:
        if hasattr(layout, "panel"):
            header, body = layout.panel("object_recreator_" + section_id, default_closed=section_id != "objects")
            header.label(text=label, icon=icon)
            if body is not None:
                draw(body, settings)
        else:
            box = layout.box()
            box.label(text=label, icon=icon)
            draw(box, settings)


def draw_result(layout, settings):
    if not settings.last_summary:
        return
    box = layout.box()
    column = box.column(align=True)
    parts = []
    for entry in settings.last_summary.split("|"):
        template, _, amount = entry.rpartition("=")
        parts.append(iface_(template) % int(amount) if template and amount.isdigit() else entry)
    for index in range(0, len(parts), RESULT_PARTS_PER_LINE):
        column.label(text=", ".join(parts[index:index + RESULT_PARTS_PER_LINE]),
                     icon="CHECKMARK" if index == 0 else "BLANK1")
    column.label(text=os.path.basename(settings.last_target) or settings.last_target, icon="FILE_SCRIPT")
    column.label(text=settings.last_size, icon="INFO")
    warnings = [line for line in settings.last_warnings.splitlines() if line]
    if warnings:
        sub = box.column(align=True)
        for line in warnings[:constants.MAX_PANEL_WARNINGS]:
            sub.label(text=line, icon="ERROR")
        if len(warnings) > constants.MAX_PANEL_WARNINGS:
            sub.operator(OP + "show_warnings", text=iface_("All %d Warnings") % len(warnings), icon="TEXT")
    if settings.last_directory:
        box.operator(OP + "open_folder", icon="FILE_FOLDER")


# ---- sidebar -------------------------------------------------------------------------

class _SidebarPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = constants.SIDEBAR_CATEGORY


class VIEW3D_PT_object_recreator(_SidebarPanel, bpy.types.Panel):
    bl_label = constants.ADDON_NAME

    def draw_header_preset(self, context):
        self.layout.operator(OP + "reset", text="", icon="LOOP_BACK", emboss=False)

    def draw(self, context):
        layout = self.layout
        settings = context.scene.object_recreator
        draw_scope(layout, context, settings)
        column = layout.column(align=True)
        column.scale_y = 1.4
        column.operator(OP + "export_file", text="Export Script (.py)", icon="EXPORT")
        row = layout.row(align=True)
        row.operator(OP + "export_text", text="Text Block", icon="TEXT")
        row.operator(OP + "copy_clipboard", text="Clipboard", icon="COPYDOWN")
        layout.operator(OP + "test", icon="SCENE_DATA")
        draw_result(layout, settings)


def _make_subpanel(section_id, label, icon, draw):
    class Subpanel(_SidebarPanel, bpy.types.Panel):
        bl_parent_id = "VIEW3D_PT_object_recreator"
        bl_options = {"DEFAULT_CLOSED"} if section_id != "objects" else set()

        def draw_header(self, context):
            self.layout.label(icon=icon)

        def draw(self, context):
            draw(self.layout, context.scene.object_recreator)

    Subpanel.__name__ = "VIEW3D_PT_object_recreator_" + section_id
    Subpanel.bl_idname = Subpanel.__name__
    Subpanel.bl_label = label
    return Subpanel


SUBPANELS = tuple(_make_subpanel(*section) for section in SECTIONS)


# ---- menus ---------------------------------------------------------------------------

def menu_export(self, context):
    self.layout.operator(OP + "export_file", text="Recreation Script (.py)")


def menu_import(self, context):
    self.layout.operator(OP + "run_file", text="Recreation Script (.py)")


def menu_object(self, context):
    layout = self.layout
    layout.separator()
    layout.operator(OP + "copy_clipboard", text="Copy as Recreation Script", icon="COPYDOWN")


MENUS = (
    (bpy.types.TOPBAR_MT_file_export, menu_export),
    (bpy.types.TOPBAR_MT_file_import, menu_import),
    (bpy.types.VIEW3D_MT_object_context_menu, menu_object),
    (bpy.types.VIEW3D_MT_object, menu_object),
)

CLASSES = (VIEW3D_PT_object_recreator,) + SUBPANELS


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    for menu, function in MENUS:
        menu.append(function)


def unregister():
    for menu, function in reversed(MENUS):
        menu.remove(function)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
