"""Open Blender's UI with the add-on and save screenshots of every screen.

    blender --factory-startup --python tests/gui_screenshots.py

Screenshots go to tests/screenshots/. Blender quits when done.
"""

import os
import sys

import bpy

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(TESTS_DIR), TESTS_DIR]
SHOTS = os.path.join(TESTS_DIR, "screenshots")
EXPORT_PATH = os.path.join(TESTS_DIR, "output", "gui_export.py")
STEP_SECONDS = 2.5
SHADER_WAIT_SECONDS = 8.0

import object_recreator  # noqa: E402
import scene_builder  # noqa: E402
from object_recreator import constants, ui  # noqa: E402

os.makedirs(SHOTS, exist_ok=True)


def _window_area(kind="VIEW_3D"):
    window = bpy.context.window_manager.windows[0]
    for area in window.screen.areas:
        if area.type == kind:
            return window, area
    return window, None


def _shot(name):
    window, area = _window_area()
    with bpy.context.temp_override(window=window, area=area):
        bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, name + ".png"), check_existing=False)
    print("SCREENSHOT", name)


def _prepare_view(shading="MATERIAL"):
    window, area = _window_area()
    space = area.spaces.active
    space.show_region_ui = True
    space.shading.type = shading
    region = next(r for r in area.regions if r.type == "UI")
    try:
        region.active_panel_category = constants.SIDEBAR_CATEGORY
    except Exception as exc:
        print("could not switch sidebar tab:", exc)
    window_region = next(r for r in area.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=window, area=area, region=window_region):
        bpy.ops.view3d.view_all(center=False)
    area.tag_redraw()


def step_reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return STEP_SECONDS


def step_setup():
    scene_builder.build(reset=False)
    # Show every sub panel open for the screenshots.
    for panel in ui.SUBPANELS:
        panel.bl_options = set()
    object_recreator.register()
    bpy.context.scene.object_recreator.scope = "SCENE"
    bpy.context.scene.object_recreator.world = True
    _prepare_view()
    return STEP_SECONDS


def step_panel():
    _prepare_view()
    _shot("01_panel_options")
    bpy.ops.object_recreator.export_file(filepath=EXPORT_PATH)
    return STEP_SECONDS


def step_result():
    _shot("02_panel_after_export")
    window, area = _window_area()
    with bpy.context.temp_override(window=window, area=area):
        bpy.ops.object_recreator.export_file("INVOKE_DEFAULT")
    return STEP_SECONDS


def step_file_browser():
    windows = bpy.context.window_manager.windows
    browser = windows[-1]
    with bpy.context.temp_override(window=browser):
        bpy.ops.screen.screenshot(filepath=os.path.join(SHOTS, "03_export_file_browser.png"), check_existing=False)
    print("SCREENSHOT 03_export_file_browser (%d windows)" % len(windows))
    area = browser.screen.areas[0]
    with bpy.context.temp_override(window=browser, area=area):
        try:
            bpy.ops.file.cancel()
        except Exception as exc:
            print("cancel:", exc)
    return STEP_SECONDS


def step_test_scene():
    window, area = _window_area()
    with bpy.context.temp_override(window=window, area=area):
        bpy.ops.object_recreator.test()
    _prepare_view()
    return SHADER_WAIT_SECONDS


def step_test_shot():
    _prepare_view()
    return 2.0


def step_test_shot2():
    _shot("04_recreated_test_scene")
    bpy.context.window.scene = bpy.data.scenes["Scene"] if bpy.context.window else None
    window = bpy.context.window_manager.windows[0]
    window.scene = bpy.data.scenes["Scene"]
    _prepare_view()
    return SHADER_WAIT_SECONDS


def step_original_shot():
    _prepare_view()
    _shot("05_original_scene")
    return STEP_SECONDS


def step_packed():
    """Export once in the Packed format so the result box shows its size."""
    bpy.context.window_manager.windows[0].scene = bpy.data.scenes["Scene"]
    bpy.data.scenes["Scene"].object_recreator.encoding = "PACKED"
    window, area = _window_area()
    with bpy.context.temp_override(window=window, area=area):
        bpy.ops.object_recreator.export_file(filepath=EXPORT_PATH.replace(".py", "_packed.py"))
    _prepare_view()
    return STEP_SECONDS


def step_packed_shot():
    _shot("07_panel_packed")
    bpy.data.scenes["Scene"].object_recreator.encoding = "COMPACT"
    return STEP_SECONDS


def step_german():
    view = bpy.context.preferences.view
    view.language = "de_DE"
    view.use_translate_interface = True
    _prepare_view()
    return STEP_SECONDS


def step_german_shot():
    _shot("06_panel_german")
    bpy.context.preferences.view.language = "en_US"
    return 1.0


def step_quit():
    print("GUI TEST DONE", [s.name for s in bpy.data.scenes])
    bpy.ops.wm.quit_blender()
    return None


STEPS = [step_reset, step_setup, step_panel, step_result, step_file_browser, step_test_scene, step_test_shot,
         step_test_shot2, step_original_shot, step_packed, step_packed_shot, step_german, step_german_shot, step_quit]


def run_next():
    step = STEPS.pop(0)
    try:
        delay = step()
    except Exception:
        import traceback
        traceback.print_exc()
        delay = STEP_SECONDS
    return delay if STEPS else None


bpy.app.timers.register(run_next, first_interval=3.0, persistent=True)
