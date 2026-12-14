"""Render the test scene, rebuild it from the generated script, render again, diff.

    blender -b --factory-startup --python tests/run_render_compare.py

Both renders are saved to tests/screenshots/ so they can be looked at.
Fails when the mean pixel difference is above MAX_MEAN_DIFFERENCE.
"""

import os
import sys

import bpy

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(TESTS_DIR), TESTS_DIR]

import scene_builder  # noqa: E402
from object_recreator.core.generator import generate  # noqa: E402
from object_recreator.core.options import ExportOptions  # noqa: E402

SHOTS = os.path.join(TESTS_DIR, "screenshots")
RESOLUTION = (480, 270)
SAMPLES = 16
SEED = 7
FRAME = 12  # mid-animation, so keyframes are part of the picture
# Mean absolute difference per channel (0..1) still counted as identical.
MAX_MEAN_DIFFERENCE = 0.002


def _render(path):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.seed = SEED
    scene.cycles.use_denoising = False
    scene.render.resolution_x, scene.render.resolution_y = RESOLUTION
    scene.render.resolution_percentage = 100
    scene.render.filepath = path
    scene.frame_set(FRAME)
    bpy.ops.render.render(write_still=True)


def _pixels(path):
    image = bpy.data.images.load(path)
    values = list(image.pixels)
    bpy.data.images.remove(image)
    return values


def main():
    os.makedirs(SHOTS, exist_ok=True)
    original = os.path.join(SHOTS, "render_original.png")
    recreated = os.path.join(SHOTS, "render_recreated.png")
    scene_builder.build()
    _render(original)
    text, report = generate(bpy.context, ExportOptions(scope="SCENE", world=True))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    namespace = {"__name__": "__main__"}
    exec(compile(text, "<recreation>", "exec"), namespace)
    _render(recreated)
    a, b = _pixels(original), _pixels(recreated)
    difference = sum(abs(x - y) for x, y in zip(a, b)) / max(1, len(a))
    status = "PASS" if difference <= MAX_MEAN_DIFFERENCE and len(a) == len(b) else "FAIL"
    print("RESULT %s render compare %s: mean difference %.5f (errors: %d)" % (
        bpy.app.version_string, status, difference, len(namespace["LOG"]["errors"])))
    sys.stdout.flush()
    os._exit(0 if status == "PASS" else 1)


main()
