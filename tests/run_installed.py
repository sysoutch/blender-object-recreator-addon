"""Check the installed extension the way a user drives it: through bpy.ops.

Install the zip into a throw-away user folder first (see README > Development):

    set BLENDER_USER_RESOURCES=<temp folder>
    blender --factory-startup --command extension install-file -r user_default -e dist/object_recreator-1.1.0.zip
    blender -b --python tests/run_installed.py
"""

import importlib
import os
import sys
import tempfile
import traceback

import bpy

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
import scene_builder  # noqa: E402

PACKAGE = "bl_ext.user_default.object_recreator"
OUT = tempfile.mkdtemp(prefix="objrec_")
RESULTS = []


def check(name, function):
    try:
        detail = function()
        RESULTS.append((name, True, detail or ""))
    except Exception:
        RESULTS.append((name, False, traceback.format_exc().strip().splitlines()[-1]))


def enabled():
    assert PACKAGE in bpy.context.preferences.addons, "extension not enabled"
    prefs = bpy.context.preferences.addons[PACKAGE].preferences
    return "prefs: folder=%r pattern=%r" % (prefs.default_directory, prefs.filename_pattern)


def defaults():
    settings = bpy.context.scene.object_recreator
    assert settings.modifiers and settings.sharp_edges, "modifiers / sharp edges not on by default"
    return "modifiers=%s sharp_edges=%s" % (settings.modifiers, settings.sharp_edges)


def export_file():
    scene_builder.build(reset=False)
    bpy.context.scene.object_recreator.scope = "SCENE"
    path = os.path.join(OUT, "scene.py")
    result = bpy.ops.object_recreator.export_file(filepath=path)
    assert result == {"FINISHED"} and os.path.getsize(path) > 1000, result
    return "%s, %d bytes, panel says: %s" % (result, os.path.getsize(path),
                                             bpy.context.scene.object_recreator.last_summary)


def export_text():
    result = bpy.ops.object_recreator.export_text(text_name="recreate_test.py")
    text = bpy.data.texts["recreate_test.py"]
    assert result == {"FINISHED"} and "def main()" in text.as_string()
    return "%d lines" % len(text.lines)


def copy_clipboard():
    result = bpy.ops.object_recreator.copy_clipboard()
    assert result == {"FINISHED"}, result
    return str(result)


def test_scene():
    result = bpy.ops.object_recreator.test()
    test = bpy.data.scenes.get("Recreator Test")
    assert result == {"FINISHED"} and test is not None
    original = len(bpy.data.scenes["Scene"].objects)
    assert len(test.objects) == original, (len(test.objects), original)
    bpy.context.window.scene = bpy.data.scenes["Scene"] if bpy.context.window else None
    return "%d objects in both scenes" % original


def edit_mode_export():
    scene = bpy.data.scenes["Scene"]
    if bpy.context.window:
        bpy.context.window.scene = scene
    cube = bpy.data.objects["HeroCube"]
    bpy.ops.object.select_all(action="DESELECT")
    cube.hide_set(False)
    cube.select_set(True)
    bpy.context.view_layer.objects.active = cube
    bpy.ops.object.mode_set(mode="EDIT")
    scene.object_recreator.scope = "SELECTED"
    result = bpy.ops.object_recreator.export_file(filepath=os.path.join(OUT, "edit.py"))
    mode = bpy.context.object.mode
    bpy.ops.object.mode_set(mode="OBJECT")
    assert result == {"FINISHED"} and mode == "EDIT", (result, mode)
    return "exported from edit mode, still in %s mode afterwards" % mode


def run_file():
    bpy.ops.wm.read_homefile(use_empty=True)
    result = bpy.ops.object_recreator.run_file(filepath=os.path.join(OUT, "scene.py"))
    count = len(bpy.context.scene.objects)
    assert result == {"FINISHED"} and count > 20, (result, count)
    return "%d objects rebuilt" % count


def packed_round_trip():
    """Export in the Packed format, then run it with Run Script File."""
    scene_builder.build(reset=False)
    settings = bpy.context.scene.object_recreator
    settings.scope = "SCENE"
    settings.encoding = "PACKED"
    path = os.path.join(OUT, "packed.py")
    try:
        result = bpy.ops.object_recreator.export_file(filepath=path)
    finally:
        settings.encoding = "COMPACT"
    assert result == {"FINISHED"}, result
    size = os.path.getsize(path)
    bpy.ops.wm.read_homefile(use_empty=True)
    result = bpy.ops.object_recreator.run_file(filepath=path)
    count = len(bpy.context.scene.objects)
    assert result == {"FINISHED"} and count > 20, (result, count)
    return "%.1f KB packed script rebuilt %d objects" % (size / 1024.0, count)


def nothing_selected():
    bpy.ops.wm.read_homefile(use_empty=True)
    try:
        result = bpy.ops.object_recreator.export_file(filepath=os.path.join(OUT, "empty.py"))
    except RuntimeError as exc:  # operator reports a warning and cancels
        return "warning: %s" % str(exc).strip()
    assert result == {"CANCELLED"}, result
    return str(result)


def reset_options():
    settings = bpy.context.scene.object_recreator
    settings.sharp_edges = False
    settings.encoding = "READABLE"
    bpy.ops.object_recreator.reset()
    assert settings.sharp_edges and settings.encoding == "COMPACT"
    return "restored defaults"


def api_import():
    api = importlib.import_module(PACKAGE + ".api")
    scene_builder.build(reset=False)
    text, report = api.generate_script(bpy.context, scope="SCENE", encoding="READABLE")
    return "api: %s" % report.summary()


def translations():
    view = bpy.context.preferences.view
    view.language = "de_DE"
    view.use_translate_interface = True
    translated = bpy.app.translations.pgettext_iface("Sharp Edges")
    view.language = "en_US"
    assert translated == "Scharfe Kanten", translated
    return "Sharp Edges -> %s" % translated


def menus():
    names = [getattr(f, "__name__", "") for f in bpy.types.TOPBAR_MT_file_export._dyn_ui_initialize()]
    assert "menu_export" in names, names
    return "File > Export entry registered"


def sidebar_tab():
    panel = bpy.types.VIEW3D_PT_object_recreator
    assert panel.bl_category == "URage" and panel.bl_region_type == "UI", panel.bl_category
    return "panel in the %s sidebar tab" % panel.bl_category


def disable_enable():
    bpy.ops.preferences.addon_disable(module=PACKAGE)
    assert not hasattr(bpy.types.Scene, "object_recreator")
    bpy.ops.preferences.addon_enable(module=PACKAGE)
    assert hasattr(bpy.types.Scene, "object_recreator")
    return "unregister + register clean"


for name, function in [("enabled", enabled), ("defaults", defaults), ("export_file", export_file),
                       ("export_text", export_text), ("copy_clipboard", copy_clipboard),
                       ("test_scene", test_scene), ("edit_mode_export", edit_mode_export),
                       ("run_file", run_file), ("packed_round_trip", packed_round_trip),
                       ("nothing_selected", nothing_selected),
                       ("reset_options", reset_options), ("api_import", api_import),
                       ("translations", translations), ("menus", menus), ("sidebar_tab", sidebar_tab),
                       ("disable_enable", disable_enable)]:
    check(name, function)

failures = 0
for name, ok, detail in RESULTS:
    failures += not ok
    print("RESULT %s %s %s: %s" % (bpy.app.version_string, "PASS" if ok else "FAIL", name, detail))
print("RESULT SUMMARY installed %s: %d failing" % (bpy.app.version_string, failures))
sys.stdout.flush()
os._exit(1 if failures else 0)
