"""Mesh geometry and mesh-related object data (vertex groups, shape keys)."""

import array

import bpy

# Attribute data type -> (foreach key, values per element, array typecode)
ATTRIBUTE_LAYOUT = {
    "FLOAT": ("value", 1, "f"),
    "INT": ("value", 1, "i"),
    "INT8": ("value", 1, "i"),
    "BOOLEAN": ("value", 1, "b"),
    "FLOAT_VECTOR": ("vector", 3, "f"),
    "FLOAT2": ("vector", 2, "f"),
    "FLOAT_COLOR": ("color", 4, "f"),
    "BYTE_COLOR": ("color_srgb", 4, "f"),
    "INT32_2D": ("value", 2, "i"),
    "INT16_2D": ("value", 2, "i"),
    "QUATERNION": ("value", 4, "f"),
    "FLOAT4X4": ("value", 16, "f"),
}
SHARP_EDGE_ATTRIBUTES = frozenset({"sharp_edge"})
SEAM_ATTRIBUTES = frozenset({"uv_seam"})  # Blender 5.x stores seams as an attribute
SHADING_ATTRIBUTES = frozenset({"sharp_face"})
CREASE_ATTRIBUTES = frozenset({"crease_vert", "crease_edge", "bevel_weight_vert", "bevel_weight_edge"})
# Written through dedicated APIs, never as plain attributes.
SPECIAL_ATTRIBUTES = frozenset({"position", "custom_normal"})
MESH_SETTINGS = (
    "use_auto_texspace", "texspace_location", "texspace_size", "use_mirror_x", "use_mirror_y",
    "use_mirror_z", "use_mirror_topology", "use_mirror_vertex_groups", "remesh_voxel_size",
    "remesh_voxel_adaptivity", "use_remesh_preserve_volume", "use_remesh_preserve_attributes",
)
SHAPE_KEY_PROPS = ("slider_min", "slider_max", "value", "interpolation", "vertex_group", "mute", "lock_shape")
SHAPE_KEY_DATA_PROPS = ("use_relative", "eval_time")


def read_array(collection, key, count, typecode):
    """``foreach_get`` into an array, falling back to a list for odd item sizes."""
    if count == 0:
        return array.array(typecode)
    if typecode == "b":
        values = [False] * count
        collection.foreach_get(key, values)
        return array.array("b", (1 if value else 0 for value in values))
    buffer = array.array(typecode, bytes(array.array(typecode).itemsize * count))
    try:
        collection.foreach_get(key, buffer)
        return buffer
    except Exception:
        values = [0.0 if typecode == "f" else 0] * count
        collection.foreach_get(key, values)
        return array.array(typecode, values)


def evaluated_mesh(ctx, obj):
    """A temporary mesh with modifiers (or curve/surface geometry) applied."""
    evaluated = obj.evaluated_get(ctx.depsgraph)
    try:
        return bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=ctx.depsgraph)
    except TypeError:
        return bpy.data.meshes.new_from_object(evaluated)


def write_mesh(ctx, mesh, key, name=None):
    """Write one mesh as a build step, named ``name`` (default: the mesh name)."""
    w = ctx.w
    options = ctx.options
    name = name or mesh.name
    w.begin_step("Mesh %s" % name, "mesh_" + name)
    vertex_count = len(mesh.vertices)
    edge_count = len(mesh.edges)
    corner_count = len(mesh.loops)
    face_count = len(mesh.polygons)
    ctx.assign("positions", read_array(mesh.vertices, "co", vertex_count * 3, "f"), "f")
    ctx.assign("edges", read_array(mesh.edges, "vertices", edge_count * 2, "i"), "i")
    ctx.assign("corner_verts", read_array(mesh.loops, "vertex_index", corner_count, "i"), "i")
    ctx.assign("corner_edges", read_array(mesh.loops, "edge_index", corner_count, "i"), "i")
    ctx.assign("face_starts", read_array(mesh.polygons, "loop_start", face_count, "i"), "i")
    w.line("me = _mesh(%r, %r, positions, edges, corner_verts, corner_edges, face_starts)" % (key, name))
    ctx.report.vertices += vertex_count
    ctx.report.faces += face_count

    domain_sizes = {"POINT": vertex_count, "EDGE": edge_count, "FACE": face_count, "CORNER": corner_count}
    uv_names = {layer.name for layer in mesh.uv_layers}
    color_names = {attribute.name for attribute in mesh.color_attributes}
    for attribute in mesh.attributes:
        name = attribute.name
        if name.startswith(".") or name in SPECIAL_ATTRIBUTES or name in uv_names:
            continue
        if not _attribute_wanted(options, name, color_names):
            continue
        layout = ATTRIBUTE_LAYOUT.get(attribute.data_type)
        if layout is None:
            ctx.report.warn("mesh %s: attribute %s (%s) is not supported" % (mesh.name, name, attribute.data_type))
            continue
        foreach_key, width, typecode = layout
        count = domain_sizes.get(attribute.domain, 0) * width
        if attribute.data_type == "BYTE_COLOR" and len(attribute.data) and not hasattr(attribute.data[0], "color_srgb"):
            foreach_key = "color"
        try:
            values = read_array(attribute.data, foreach_key, count, typecode)
        except Exception as exc:
            ctx.report.warn("mesh %s: attribute %s: %s" % (mesh.name, name, exc))
            continue
        w.line("_attr(me, %r, %r, %r, %s)" % (name, attribute.domain, attribute.data_type,
                                             ctx.array(values, typecode)))

    if options.seams and edge_count and not any(name in mesh.attributes for name in SEAM_ATTRIBUTES):
        seams = read_array(mesh.edges, "use_seam", edge_count, "b")
        if any(seams):
            w.line("_edge_flags(me, 'use_seam', %s)" % ctx.array(seams, "b"))

    if options.uv_maps:
        active = mesh.uv_layers.active
        for layer in mesh.uv_layers:
            values = read_array(layer.data, "uv", corner_count * 2, "f")
            w.line("_uv(me, %r, %s, %r, %r)" % (layer.name, ctx.array(values, "f"),
                                               active is not None and layer.name == active.name,
                                               layer.active_render))

    if options.color_attributes and mesh.color_attributes:
        colors = mesh.color_attributes
        active = colors.active_color.name if colors.active_color else None
        render_index = colors.render_color_index
        render = colors[render_index].name if 0 <= render_index < len(colors) else None
        w.line("_color_roles(me, %r, %r)" % (active, render))

    if options.custom_normals and getattr(mesh, "has_custom_normals", False):
        source = mesh.corner_normals if hasattr(mesh, "corner_normals") else mesh.loops
        key_name = "vector" if hasattr(mesh, "corner_normals") else "normal"
        normals = read_array(source, key_name, corner_count * 3, "f")
        w.line("_normals(me, %s)" % ctx.array(normals, "f"))

    if options.materials:
        keys = [ctx.key(material) if material is not None and material.as_pointer() in ctx.export.materials
                else (material.name if material is not None else None) for material in mesh.materials]
        if keys:
            w.line("_mats(me, %r)" % keys)

    base = ctx.baseline(mesh)
    settings = [(name, ctx.v(getattr(mesh, name))) for name in MESH_SETTINGS
                if hasattr(mesh, name) and not mesh.is_property_readonly(name)]
    if base is not None:
        settings = [(name, code) for name, code in settings
                    if not hasattr(base, name) or ctx.v(getattr(base, name)) != code]
    if settings:
        w.line("_props(me, %s)" % ctx.dict_code(settings))
    w.end_step()
    ctx.report.count("meshes")


def _attribute_wanted(options, name, color_names):
    if name in SHARP_EDGE_ATTRIBUTES:
        return options.sharp_edges
    if name in SEAM_ATTRIBUTES:
        return options.seams
    if name in SHADING_ATTRIBUTES:
        return options.smooth_shading
    if name in CREASE_ATTRIBUTES:
        return options.creases
    if name in color_names:
        return options.color_attributes
    if name == "material_index":
        return True
    return options.generic_attributes


def write_vertex_groups(ctx, obj, mesh):
    """Emit ``_vgroups(O, ...)`` lines inside the current step."""
    if not obj.vertex_groups:
        return
    members = {group.index: ([], []) for group in obj.vertex_groups}
    for vertex in mesh.vertices:
        for element in vertex.groups:
            entry = members.get(element.group)
            if entry is not None:
                entry[0].append(vertex.index)
                entry[1].append(element.weight)
    w = ctx.w
    w.line("_vgroups(O, [")
    w.depth += 1
    for group in obj.vertex_groups:
        indices, weights = members[group.index]
        w.line("(%r, %s, %s, %s)," % (group.name, ctx.dict_code([("lock_weight", ctx.v(group.lock_weight))]),
                                      ctx.array(indices, "i"), ctx.array(weights, "f")))
    w.depth -= 1
    w.line("])")
    if obj.vertex_groups.active is not None:
        w.line("O.vertex_groups.active_index = %d" % obj.vertex_groups.active_index)


def write_shape_keys(ctx, obj, mesh):
    keys = mesh.shape_keys
    if keys is None or not keys.key_blocks:
        return
    w = ctx.w
    key_props = [(name, ctx.v(getattr(keys, name))) for name in SHAPE_KEY_DATA_PROPS if hasattr(keys, name)]
    w.line("_shape_keys(O, %s, [" % ctx.dict_code(key_props))
    w.depth += 1
    for block in keys.key_blocks:
        props = [(name, ctx.v(getattr(block, name))) for name in SHAPE_KEY_PROPS if hasattr(block, name)]
        if block.relative_key is not None and block.relative_key != block:
            props.append(("relative_key", ctx.v(block.relative_key.name)))
        positions = read_array(block.data, "co", len(block.data) * 3, "f")
        w.line("(%r, %s, %s)," % (block.name, ctx.dict_code(props), ctx.array(positions, "f")))
    w.depth -= 1
    w.line("])")
    w.line("O.active_shape_key_index = %d" % obj.active_shape_key_index)
