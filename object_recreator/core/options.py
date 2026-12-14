"""Plain export options, independent of Blender property groups.

The UI stores its settings in a ``PropertyGroup``; :func:`from_settings`
turns them into this dataclass so the generator can also be driven from
Python (see ``object_recreator.api``) without touching the scene.
"""

from dataclasses import dataclass, fields

# Which objects are exported.
SCOPE_SELECTED = "SELECTED"
SCOPE_VISIBLE = "VISIBLE"
SCOPE_COLLECTION = "COLLECTION"
SCOPE_SCENE = "SCENE"

# How the script is written: compressed arrays, plain lists, or the whole
# build code compressed into one block.
ENCODING_COMPACT = "COMPACT"
ENCODING_READABLE = "READABLE"
ENCODING_PACKED = "PACKED"

# Where recreated objects are linked when the script runs.
COLLECTIONS_KEEP = "KEEP"
COLLECTIONS_NEW = "NEW"
COLLECTIONS_ACTIVE = "ACTIVE"

# Which images are embedded into the script.
IMAGES_REFERENCE = "REFERENCE"
IMAGES_EMBED_PACKED = "EMBED_PACKED"
IMAGES_EMBED_ALL = "EMBED_ALL"


@dataclass
class ExportOptions:
    # What to export
    scope: str = SCOPE_SELECTED
    include_dependencies: bool = True
    include_children: bool = False

    # Object level
    modifiers: bool = True
    apply_modifiers: bool = False
    constraints: bool = True
    parenting: bool = True
    collections: bool = True
    custom_properties: bool = True
    animation: bool = True
    visibility: bool = True
    convert_unsupported: bool = True

    # Mesh data
    sharp_edges: bool = True
    smooth_shading: bool = True
    seams: bool = True
    creases: bool = True
    uv_maps: bool = True
    color_attributes: bool = True
    custom_normals: bool = True
    generic_attributes: bool = True
    vertex_groups: bool = True
    shape_keys: bool = True

    # Shading
    materials: bool = True
    node_trees: bool = True
    images: str = IMAGES_EMBED_PACKED
    world: bool = False

    # Script
    encoding: str = ENCODING_COMPACT
    skip_defaults: bool = True  # leave out settings still at their default
    float_precision: int = 0  # 0 = exact (repr), otherwise decimals
    collection_mode: str = COLLECTIONS_KEEP
    new_collection_name: str = "Recreated"
    clear_scene: bool = False
    select_result: bool = True
    header_comment: str = ""

    @classmethod
    def field_names(cls):
        return [field.name for field in fields(cls)]


def from_settings(settings, **overrides):
    """Build options from an ``ObjectRecreatorSettings`` property group."""
    values = {}
    for name in ExportOptions.field_names():
        if hasattr(settings, name):
            values[name] = getattr(settings, name)
    values.update(overrides)
    return ExportOptions(**values)
