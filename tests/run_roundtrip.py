"""Round-trip test: build a scene, export it, rebuild it in an empty file, compare.

Run with any Blender 4.2+::

    blender -b --factory-startup --python tests/run_roundtrip.py

Generated scripts are kept in tests/output/<blender version>/ for inspection.
Exit code is 1 when any variant fails.
"""

import os
import sys
import traceback

import bpy

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(TESTS_DIR)
sys.path[:0] = [REPO_DIR, TESTS_DIR]

import object_recreator  # noqa: E402
import scene_builder  # noqa: E402
import snapshot  # noqa: E402
from object_recreator.core.defaults import TEMP_NAME  # noqa: E402
from object_recreator.core.generator import generate  # noqa: E402
from object_recreator.core.options import ExportOptions  # noqa: E402

OUTPUT_DIR = os.path.join(TESTS_DIR, "output", "%d.%d" % bpy.app.version[:2])


def _select(names):
    bpy.ops.object.select_all(action="DESELECT")
    for name in names:
        obj = bpy.data.objects[name]
        obj.hide_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj


def _run_script(path):
    with open(path, encoding="utf-8") as stream:
        source = stream.read()
    namespace = {"__name__": "__main__", "__file__": path}
    exec(compile(source, path, "exec"), namespace)
    return namespace["LOG"]


def _rebuild(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _run_script(path)


def _leftover_baselines():
    """Temporary baseline datablocks still in the file (must be none)."""
    found = []
    for attr in dir(bpy.data):
        collection = getattr(bpy.data, attr, None)
        if isinstance(collection, bpy.types.bpy_prop_collection):
            try:
                found += ["%s:%s" % (attr, idb.name) for idb in collection
                          if getattr(idb, "name", "").startswith(TEMP_NAME)]
            except TypeError:
                continue
    return found


def check_full(name, **option_overrides):
    """Everything in the scene must come back identical."""
    scene_builder.build()
    expected = snapshot.snapshot()
    options = ExportOptions(scope="SCENE", world=True, **option_overrides)
    text, report = generate(bpy.context, options)
    problems = ["baseline datablock left behind: %s" % item for item in _leftover_baselines()]
    if snapshot.snapshot() != expected:
        problems.append("exporting changed the scene")
    path = os.path.join(OUTPUT_DIR, name + ".py")
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(text)
    if options.encoding == "PACKED" and ("def build_" in text or "SETTINGS = {" not in text):
        problems.append("packed script must hide build code and keep SETTINGS readable")
    log = _rebuild(path)
    actual = snapshot.snapshot()
    problems += snapshot.compare(expected, actual)
    return problems, report, log


def check_apply_modifiers():
    scene_builder.build()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    cube = bpy.data.objects["HeroCube"].evaluated_get(depsgraph).to_mesh()
    expected_counts = (len(cube.vertices), len(cube.polygons))
    options = ExportOptions(scope="SCENE", apply_modifiers=True)
    text, report = generate(bpy.context, options)
    path = os.path.join(OUTPUT_DIR, "apply_modifiers.py")
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(text)
    log = _rebuild(path)
    problems = []
    cube = bpy.data.objects["HeroCube"]
    if cube.modifiers:
        problems.append("modifiers should be applied, found %r" % [m.name for m in cube.modifiers])
    counts = (len(cube.data.vertices), len(cube.data.polygons))
    if counts != expected_counts:
        problems.append("applied mesh counts %r != evaluated %r" % (counts, expected_counts))
    sharp = sum(1 for edge in cube.data.edges if edge.use_edge_sharp)
    if not sharp:
        problems.append("sharp edges lost when applying modifiers")
    return problems, report, log


def check_selection_and_new_collection():
    scene_builder.build()
    _select(["HeroCube"])
    world_matrix = snapshot._matrix(bpy.data.objects["HeroCube"].matrix_world)
    bpy.data.objects["HeroCube"].animation_data_clear()  # keyframes are parent-space
    options = ExportOptions(scope="SELECTED", collection_mode="NEW", new_collection_name="Imported")
    text, report = generate(bpy.context, options)
    path = os.path.join(OUTPUT_DIR, "selected_new_collection.py")
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(text)
    log = _rebuild(path)
    problems = []
    names = sorted(obj.name for obj in bpy.context.scene.objects)
    if names != ["HeroCube"]:
        problems.append("expected only HeroCube, got %r" % names)
    imported = bpy.data.collections.get("Imported")
    if imported is None or "HeroCube" not in imported.all_objects:
        problems.append("HeroCube is not inside the new 'Imported' collection")
    cube = bpy.data.objects.get("HeroCube")
    if cube is not None and snapshot._matrix(cube.matrix_world) != world_matrix:
        problems.append("world transform changed without the parent")
    if cube is not None and not cube.select_get():
        problems.append("result is not selected")
    return problems, report, log


def check_options_off():
    """Unticking mesh options must drop that data."""
    scene_builder.build()
    _select(["HeroCube"])
    options = ExportOptions(scope="SELECTED", sharp_edges=False, seams=False, modifiers=False,
                            uv_maps=False, vertex_groups=False, shape_keys=False, materials=False)
    text, report = generate(bpy.context, options)
    path = os.path.join(OUTPUT_DIR, "options_off.py")
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(text)
    log = _rebuild(path)
    cube = bpy.data.objects["HeroCube"]
    problems = []
    if any(edge.use_edge_sharp for edge in cube.data.edges):
        problems.append("sharp edges exported although disabled")
    if any(edge.use_seam for edge in cube.data.edges):
        problems.append("seams exported although disabled")
    if cube.modifiers:
        problems.append("modifiers exported although disabled")
    if cube.data.uv_layers or cube.vertex_groups or cube.data.shape_keys or cube.data.materials:
        problems.append("uv / groups / shape keys / materials exported although disabled")
    return problems, report, log


def check_addon_registration():
    problems = []
    try:
        object_recreator.register()
        settings = bpy.context.scene.object_recreator
        if not (settings.modifiers and settings.sharp_edges):
            problems.append("modifiers and sharp edges must be on by default")
        for op in ("export_file", "export_text", "copy_clipboard", "test", "run_file", "reset"):
            if not hasattr(bpy.ops.object_recreator, op):
                problems.append("operator %s missing" % op)
        object_recreator.unregister()
    except Exception:
        problems.append(traceback.format_exc())
    return problems, None, {"errors": [], "warnings": []}


VARIANTS = (
    ("registration", check_addon_registration),
    ("full_compact", lambda: check_full("full_compact")),
    ("full_readable", lambda: check_full("full_readable", encoding="READABLE")),
    ("full_packed", lambda: check_full("full_packed", encoding="PACKED")),
    ("full_every_value", lambda: check_full("full_every_value", skip_defaults=False)),
    ("apply_modifiers", check_apply_modifiers),
    ("selected_new_collection", check_selection_and_new_collection),
    ("options_off", check_options_off),
)


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    selected = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    failures = 0
    for name, check in VARIANTS:
        if selected and name not in selected:
            continue
        try:
            problems, report, log = check()
        except Exception:
            problems, report, log = [traceback.format_exc()], None, {"errors": [], "warnings": []}
        problems = list(problems) + ["runtime error: " + error for error in log.get("errors", [])]
        status = "PASS" if not problems else "FAIL"
        failures += bool(problems)
        detail = ""
        if report is not None:
            detail = " | %s | %s | %d export warnings" % (report.summary(), report.size_text(), len(report.warnings))
        print("RESULT %s %s %s%s | %d runtime warnings" % (
            bpy.app.version_string, status, name, detail, len(log.get("warnings", []))))
        for problem in problems:
            print("   -", problem)
        if report is not None:
            for warning in report.warnings:
                print("   export warning:", warning)
        for warning in log.get("warnings", [])[:40]:
            print("   runtime warning:", warning)
    print("RESULT SUMMARY %s: %d failing variant(s)" % (bpy.app.version_string, failures))
    sys.stdout.flush()
    os._exit(1 if failures else 0)


main()
