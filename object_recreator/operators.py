"""Operators: export to file / text block / clipboard, test, run, reset."""

import os
import traceback

import bpy
from bpy.props import StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import constants, preferences, ui
from .core.generator import NothingToExport, generate
from .core.options import from_settings
from .properties import store_result

TEST_SCENE_NAME = "Recreator Test"
# Module name used when running a generated script ourselves, so its
# ``if __name__ == "__main__"`` block does not fire before SETTINGS are set.
SCRIPT_MODULE_NAME = "object_recreator_script"


def _settings(context):
    return context.scene.object_recreator


def _base_name(context):
    obj = context.active_object
    if obj is not None and _settings(context).scope == "SELECTED":
        name = obj.name
    else:
        name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] or context.scene.name
    return bpy.path.clean_name(name)


def _run_generate(operator, context, **overrides):
    """Generate the script, reporting problems on ``operator``. None on failure."""
    settings = _settings(context)
    # Edit-mode changes only reach the mesh in object mode; switch, then go back.
    previous_mode = context.object.mode if context.object is not None else "OBJECT"
    if previous_mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    try:
        text, report = generate(context, from_settings(settings, **overrides))
    except NothingToExport as exc:
        operator.report({"WARNING"}, str(exc))
        return None, None
    except Exception as exc:
        traceback.print_exc()
        operator.report({"ERROR"}, "Export failed: %s (see the system console)" % exc)
        return None, None
    finally:
        if previous_mode != "OBJECT" and context.object is not None:
            try:
                bpy.ops.object.mode_set(mode=previous_mode)
            except RuntimeError:
                pass
    prefs = preferences.get(context)
    if report.warnings and (prefs is None or prefs.console_warnings):
        print("[Object Recreator] %d warning(s):" % len(report.warnings))
        for warning in report.warnings:
            print("  -", warning)
    return text, report


def _finish_report(operator, report, target):
    message = "%s -> %s (%s)" % (report.summary(), target, report.size_text())
    if report.warnings:
        message += ", %d warning(s)" % len(report.warnings)
    operator.report({"INFO"}, message)


class OBJECT_RECREATOR_OT_export_file(bpy.types.Operator, ExportHelper):
    """Write a Python script that recreates the objects in any Blender"""

    bl_idname = constants.OPERATOR_PREFIX + ".export_file"
    bl_label = "Export Recreation Script"
    bl_options = {"REGISTER"}

    filename_ext = ".py"
    filter_glob: StringProperty(default="*.py", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.scene is not None

    def invoke(self, context, event):
        prefs = preferences.get(context)
        pattern = prefs.filename_pattern if prefs else constants.DEFAULT_FILENAME
        filename = pattern.replace("{name}", _base_name(context))
        if not filename.lower().endswith(".py"):
            filename += ".py"
        directory = bpy.path.abspath(prefs.default_directory) if prefs and prefs.default_directory else ""
        if not directory:
            directory = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else os.path.expanduser("~")
        self.filepath = os.path.join(directory, filename)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def draw(self, context):
        ui.draw_export_options(self.layout, context, in_file_browser=True)

    def execute(self, context):
        text, report = _run_generate(self, context)
        if text is None:
            return {"CANCELLED"}
        path = bpy.path.ensure_ext(self.filepath, ".py")
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(text)
        except OSError as exc:
            self.report({"ERROR"}, "Could not write %s: %s" % (path, exc))
            return {"CANCELLED"}
        store_result(_settings(context), report, path, os.path.dirname(path))
        _finish_report(self, report, os.path.basename(path))
        return {"FINISHED"}


class OBJECT_RECREATOR_OT_export_text(bpy.types.Operator):
    """Write the recreation script into a Text block of this .blend file"""

    bl_idname = constants.OPERATOR_PREFIX + ".export_text"
    bl_label = "Export to Text Block"
    bl_options = {"REGISTER", "UNDO"}

    text_name: StringProperty(name="Text Name", default="",
                              description="Name of the text block. Empty: derived from the objects")

    def execute(self, context):
        text, report = _run_generate(self, context)
        if text is None:
            return {"CANCELLED"}
        name = self.text_name or constants.DEFAULT_TEXT_NAME.replace("{name}", _base_name(context))
        block = bpy.data.texts.get(name) or bpy.data.texts.new(name)
        block.clear()
        block.write(text)
        block.cursor_set(0)
        prefs = preferences.get(context)
        if prefs is None or prefs.show_text_editor:
            _show_text(context, block)
        store_result(_settings(context), report, "Text: " + block.name)
        _finish_report(self, report, block.name)
        return {"FINISHED"}


def _show_text(context, block):
    screen = context.window.screen if context.window else None
    if screen is None:
        return
    for area in screen.areas:
        if area.type == "TEXT_EDITOR":
            area.spaces.active.text = block
            area.tag_redraw()
            return


class OBJECT_RECREATOR_OT_copy_clipboard(bpy.types.Operator):
    """Copy the recreation script to the clipboard"""

    bl_idname = constants.OPERATOR_PREFIX + ".copy_clipboard"
    bl_label = "Copy Recreation Script"
    bl_options = {"REGISTER"}

    def execute(self, context):
        text, report = _run_generate(self, context)
        if text is None:
            return {"CANCELLED"}
        if report.size_bytes > constants.CLIPBOARD_WARN_BYTES:
            self.report({"WARNING"}, "Script is %s; consider exporting to a file" % report.size_text())
        context.window_manager.clipboard = text
        store_result(_settings(context), report, "Clipboard")
        _finish_report(self, report, "clipboard")
        return {"FINISHED"}


def run_script_text(context, text, settings_overrides=None, filename="<recreation script>"):
    """Execute a recreation script and return its log ``{"warnings", "errors"}``."""
    namespace = {"__name__": SCRIPT_MODULE_NAME, "__file__": filename}
    exec(compile(text, filename, "exec"), namespace)
    if "main" not in namespace:
        raise ValueError("This is not an Object Recreator script (no main())")
    if settings_overrides and isinstance(namespace.get("SETTINGS"), dict):
        namespace["SETTINGS"].update(settings_overrides)
    return namespace["main"]()


class OBJECT_RECREATOR_OT_test(bpy.types.Operator):
    """Generate the script and run it in a new scene, to check the result side by side"""

    bl_idname = constants.OPERATOR_PREFIX + ".test"
    bl_label = "Test in New Scene"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        text, report = _run_generate(self, context)
        if text is None:
            return {"CANCELLED"}
        source_scene = context.scene
        scene = bpy.data.scenes.new(TEST_SCENE_NAME)
        scene.render.engine = source_scene.render.engine
        scene.world = source_scene.world
        scene.frame_start, scene.frame_end = source_scene.frame_start, source_scene.frame_end
        context.window.scene = scene
        try:
            log = run_script_text(bpy.context, text, {"clear_scene": False, "collection_mode": "KEEP"})
        except Exception as exc:
            traceback.print_exc()
            self.report({"ERROR"}, "Test run failed: %s" % exc)
            return {"CANCELLED"}
        store_result(source_scene.object_recreator, report, "Scene: " + scene.name)
        errors = len(log.get("errors", ())) if isinstance(log, dict) else 0
        warnings = len(log.get("warnings", ())) if isinstance(log, dict) else 0
        level = {"WARNING"} if errors else {"INFO"}
        self.report(level, "Recreated in scene '%s': %d error(s), %d runtime warning(s). "
                           "Switch scenes to compare." % (scene.name, errors, warnings))
        return {"FINISHED"}


class OBJECT_RECREATOR_OT_run_file(bpy.types.Operator, ImportHelper):
    """Run a recreation script (.py) made by Object Recreator in the current scene"""

    bl_idname = constants.OPERATOR_PREFIX + ".run_file"
    bl_label = "Run Recreation Script"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".py"
    filter_glob: StringProperty(default="*.py", options={"HIDDEN"})

    def execute(self, context):
        try:
            with open(self.filepath, encoding="utf-8") as stream:
                text = stream.read()
        except OSError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if "OBJREC" not in text and "_step(label, step)" not in text:
            self.report({"ERROR"}, "Not an Object Recreator script")
            return {"CANCELLED"}
        try:
            log = run_script_text(context, text, filename=self.filepath)
        except Exception as exc:
            traceback.print_exc()
            self.report({"ERROR"}, "Script failed: %s" % exc)
            return {"CANCELLED"}
        errors = len(log.get("errors", ())) if isinstance(log, dict) else 0
        self.report({"WARNING"} if errors else {"INFO"},
                    "Ran %s (%d error(s))" % (os.path.basename(self.filepath), errors))
        return {"FINISHED"}


class OBJECT_RECREATOR_OT_reset(bpy.types.Operator):
    """Reset all export options to their defaults"""

    bl_idname = constants.OPERATOR_PREFIX + ".reset"
    bl_label = "Reset Options"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = _settings(context)
        for prop in settings.bl_rna.properties:
            if prop.identifier != "rna_type" and not prop.is_readonly:
                settings.property_unset(prop.identifier)
        return {"FINISHED"}


class OBJECT_RECREATOR_OT_open_folder(bpy.types.Operator):
    """Open the folder of the last exported script"""

    bl_idname = constants.OPERATOR_PREFIX + ".open_folder"
    bl_label = "Open Folder"

    @classmethod
    def poll(cls, context):
        return bool(_settings(context).last_directory)

    def execute(self, context):
        bpy.ops.wm.path_open(filepath=_settings(context).last_directory)
        return {"FINISHED"}


class OBJECT_RECREATOR_OT_show_warnings(bpy.types.Operator):
    """Show every warning of the last export"""

    bl_idname = constants.OPERATOR_PREFIX + ".show_warnings"
    bl_label = "Export Warnings"

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=600)

    def draw(self, context):
        column = self.layout.column(align=True)
        for line in _settings(context).last_warnings.splitlines():
            column.label(text=line, icon="DOT")

    def execute(self, context):
        return {"FINISHED"}


CLASSES = (
    OBJECT_RECREATOR_OT_export_file,
    OBJECT_RECREATOR_OT_export_text,
    OBJECT_RECREATOR_OT_copy_clipboard,
    OBJECT_RECREATOR_OT_test,
    OBJECT_RECREATOR_OT_run_file,
    OBJECT_RECREATOR_OT_reset,
    OBJECT_RECREATOR_OT_open_folder,
    OBJECT_RECREATOR_OT_show_warnings,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
