"""Object Recreator by URage.

Turns objects into a standalone Python script that rebuilds them in any
Blender: geometry with every mesh attribute, modifiers, materials with full
node trees, node groups, collections, parenting, armatures and animation.
"""

bl_info = {
    "name": "Object Recreator",
    "author": "URage",
    "version": (1, 1, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > Recreator, File > Export > Recreation Script (.py)",
    "description": "Export objects as a Python script that recreates them in any Blender",
    "doc_url": "https://urage.net",
    "category": "Import-Export",
}

if "bpy" in locals():
    import importlib

    from .core import (codec, collect, context, generator, options, pyfmt, report, rna, runtime,
                       writer)
    from .core.exporters import animation, data, ids, meshes, modifiers, nodes, objects

    for _module in (options, pyfmt, codec, writer, report, rna, runtime, context, collect,
                    ids, meshes, data, nodes, modifiers, objects, animation, generator):
        importlib.reload(_module)
    importlib.reload(constants)
    importlib.reload(properties)
    importlib.reload(preferences)
    importlib.reload(ui)
    importlib.reload(operators)
    importlib.reload(api)
    importlib.reload(translations)
else:
    from . import api, constants, operators, preferences, properties, translations, ui

import bpy  # noqa: E402,F401

MODULES = (translations, preferences, properties, operators, ui)


def register():
    for module in MODULES:
        module.register()


def unregister():
    for module in reversed(MODULES):
        module.unregister()
