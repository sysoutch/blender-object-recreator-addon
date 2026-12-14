"""Scene settings shown in the sidebar panel and the export file browser."""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, StringProperty

from .core import options as opt

# Most decimals offered for rounded floats (0 keeps every float exact).
MAX_FLOAT_PRECISION = 9

SCOPE_ITEMS = (
    (opt.SCOPE_SELECTED, "Selected", "Selected objects", "RESTRICT_SELECT_OFF", 0),
    (opt.SCOPE_VISIBLE, "Visible", "Objects visible in the viewport", "HIDE_OFF", 1),
    (opt.SCOPE_COLLECTION, "Collection", "Objects in the active collection and its children",
     "OUTLINER_COLLECTION", 2),
    (opt.SCOPE_SCENE, "Scene", "Every object in the scene", "SCENE_DATA", 3),
)
ENCODING_ITEMS = (
    (opt.ENCODING_COMPACT, "Compact",
     "Pack large arrays (vertices, UVs, weights) as compressed text: small, fast and exact", 0),
    (opt.ENCODING_READABLE, "Readable",
     "Write every array as a plain Python list: easy to read and edit, but large", 1),
    (opt.ENCODING_PACKED, "Packed",
     "Compress the whole build code into one block: smallest file, but only the settings "
     "at the top stay readable", 2),
)
COLLECTION_ITEMS = (
    (opt.COLLECTIONS_KEEP, "Original Collections",
     "Rebuild the original collection hierarchy under the scene", 0),
    (opt.COLLECTIONS_NEW, "New Collection", "Put everything into one new collection", 1),
    (opt.COLLECTIONS_ACTIVE, "Active Collection",
     "Link the objects to whatever collection is active when the script runs", 2),
)
IMAGE_ITEMS = (
    (opt.IMAGES_REFERENCE, "Reference Files", "Write image file paths only", 0),
    (opt.IMAGES_EMBED_PACKED, "Embed Packed",
     "Embed packed images in the script, reference the others by file path", 1),
    (opt.IMAGES_EMBED_ALL, "Embed All",
     "Embed every image so the script works on any computer (can get large)", 2),
)

_defaults = opt.ExportOptions()


def _bool(name, description, default=None):
    return BoolProperty(name=name, description=description,
                        default=getattr(_defaults, default) if isinstance(default, str) else bool(default))


class ObjectRecreatorSettings(bpy.types.PropertyGroup):
    # ---- what -------------------------------------------------------------------
    scope: EnumProperty(name="Scope", description="Which objects to write into the script",
                        items=SCOPE_ITEMS, default=_defaults.scope)
    include_dependencies: _bool(
        "Dependencies",
        "Also export objects the chosen ones need: modifier and constraint targets, "
        "armatures, bevel objects, instanced collections, bone shapes", "include_dependencies")
    include_children: _bool("Children", "Also export all children of the chosen objects",
                            "include_children")

    # ---- object level --------------------------------------------------------
    modifiers: _bool("Modifiers", "Keep the modifier stack with all its settings "
                     "(geometry nodes included)", "modifiers")
    apply_modifiers: _bool("Apply Modifiers",
                           "Write the final evaluated mesh instead of the modifier stack", "apply_modifiers")
    constraints: _bool("Constraints", "Object and bone constraints", "constraints")
    parenting: _bool("Parenting", "Keep parent/child relations between exported objects", "parenting")
    collections: _bool("Collections", "Rebuild the collections the objects are in", "collections")
    custom_properties: _bool("Custom Props", "Object and bone custom properties", "custom_properties")
    animation: _bool("Animation", "Keyframes of objects, their data and shape keys", "animation")
    visibility: _bool("Visibility", "Viewport/render visibility and ray visibility", "visibility")
    convert_unsupported: _bool(
        "Other Types as Mesh",
        "Export surfaces, hair curves and point clouds as meshes instead of skipping them", "convert_unsupported")

    # ---- mesh data -------------------------------------------------------------
    sharp_edges: _bool("Sharp Edges", "Keep edges marked sharp", "sharp_edges")
    smooth_shading: _bool("Shading", "Keep smooth/flat shading per face (sharp faces)", "smooth_shading")
    seams: _bool("UV Seams", "Keep edges marked as UV seams", "seams")
    creases: _bool("Creases", "Keep edge and vertex creases and bevel weights", "creases")
    uv_maps: _bool("UV Maps", "All UV maps", "uv_maps")
    color_attributes: _bool("Colors", "Vertex and corner colors", "color_attributes")
    custom_normals: _bool("Normals", "Custom split normals", "custom_normals")
    generic_attributes: _bool("Attributes",
                              "Every other named attribute (geometry nodes data, material index...)",
                              "generic_attributes")
    vertex_groups: _bool("Vertex Groups", "Vertex groups with all weights", "vertex_groups")
    shape_keys: _bool("Shape Keys", "Shape keys with their settings", "shape_keys")

    # ---- shading ------------------------------------------------------------------
    materials: _bool("Materials", "Materials and material slots", "materials")
    node_trees: _bool("Node Trees", "Full shader node trees and node groups "
                      "(geometry nodes groups used by modifiers too)", "node_trees")
    images: EnumProperty(name="Images", description="How textures used by materials are stored",
                         items=IMAGE_ITEMS, default=_defaults.images)
    world: _bool("World", "Also recreate the scene's world (environment lighting)", "world")

    # ---- script -------------------------------------------------------------------
    encoding: EnumProperty(name="Format", description="How the script is written",
                           items=ENCODING_ITEMS, default=_defaults.encoding)
    skip_defaults: _bool(
        "Skip Defaults",
        "Leave out settings that still have the value a new datablock gets anyway: much smaller "
        "scripts. Turn off to write every setting (safest when the script runs in a Blender "
        "version whose defaults differ)", "skip_defaults")
    float_precision: IntProperty(
        name="Float Decimals",
        description="Round floats in readable values to this many decimals (0 = exact)",
        default=_defaults.float_precision, min=0, max=MAX_FLOAT_PRECISION)
    collection_mode: EnumProperty(name="Target", description="Where the script puts the objects",
                                  items=COLLECTION_ITEMS, default=_defaults.collection_mode)
    new_collection_name: StringProperty(name="Collection Name", default=_defaults.new_collection_name,
                                        description="Name of the collection created by the script")
    clear_scene: _bool("Clear Scene First",
                       "The script deletes every object of the scene it runs in before recreating. "
                       "Use with care", "clear_scene")
    select_result: _bool("Select Result", "Select the recreated objects when the script finishes",
                         "select_result")
    header_comment: StringProperty(name="Note", description="Extra text written into the script header",
                                   default="")

    # ---- last result (shown in the panel) ------------------------------------------------
    last_summary: StringProperty(options={"SKIP_SAVE"})
    last_target: StringProperty(options={"SKIP_SAVE"})
    last_size: StringProperty(options={"SKIP_SAVE"})
    last_warnings: StringProperty(options={"SKIP_SAVE"})
    last_directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})


def store_result(settings, report, target, directory=""):
    # "template=amount" pairs so the panel can translate each part.
    settings.last_summary = "|".join("%s=%d" % part for part in report.summary_parts())
    settings.last_target = target
    settings.last_size = "%s in %.2f s" % (report.size_text(), report.seconds)
    settings.last_warnings = "\n".join(report.warnings)
    settings.last_directory = directory


def register():
    bpy.utils.register_class(ObjectRecreatorSettings)
    bpy.types.Scene.object_recreator = PointerProperty(type=ObjectRecreatorSettings)


def unregister():
    del bpy.types.Scene.object_recreator
    bpy.utils.unregister_class(ObjectRecreatorSettings)
