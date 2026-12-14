"""Describe a scene as plain data so an original and its recreation can be compared."""

import hashlib
import struct

import bpy

# Decimals kept when hashing float data (recreation must be bit exact for
# float32 data; rounding only hides harmless float64 print noise).
ROUND = 4


def _digest(values):
    hasher = hashlib.sha1()
    for value in values:
        if isinstance(value, float):
            value = round(value, ROUND) + 0.0
        hasher.update(repr(value).encode())
    return hasher.hexdigest()[:12]


def _flat(collection, key, count):
    values = [0.0] * count
    if count:
        collection.foreach_get(key, values)
    return values


def _matrix(matrix):
    return tuple(round(value, ROUND) + 0.0 for row in matrix for value in row)


def mesh_info(mesh):
    info = {
        "counts": (len(mesh.vertices), len(mesh.edges), len(mesh.loops), len(mesh.polygons)),
        "positions": _digest(_flat(mesh.vertices, "co", len(mesh.vertices) * 3)),
        "faces": _digest(_flat(mesh.loops, "vertex_index", len(mesh.loops))),
        "seams": sum(1 for edge in mesh.edges if edge.use_seam),
        "sharp": sum(1 for edge in mesh.edges if edge.use_edge_sharp),
        "smooth": sum(1 for face in mesh.polygons if face.use_smooth),
        "materials": [material.name if material else None for material in mesh.materials],
        "uv": {layer.name: _digest(_flat(layer.data, "uv", len(layer.data) * 2)) for layer in mesh.uv_layers},
        "attributes": {},
        "active_color": mesh.color_attributes.active_color_name if mesh.color_attributes else None,
        "custom_normals": getattr(mesh, "has_custom_normals", False),
    }
    for attribute in mesh.attributes:
        if attribute.name.startswith(".") or attribute.name in ("position",) or attribute.name in mesh.uv_layers:
            continue
        sample = []
        for element in list(attribute.data)[:64]:
            for key in ("value", "vector", "color"):
                if hasattr(element, key):
                    value = getattr(element, key)
                    sample.append(tuple(value) if hasattr(value, "__len__") else value)
                    break
        info["attributes"][attribute.name] = (attribute.domain, attribute.data_type, _digest(sample))
    if mesh.shape_keys is not None:
        info["shape_keys"] = [
            (block.name, round(block.value, ROUND), round(block.slider_max, ROUND),
             block.relative_key.name, block.vertex_group, _digest(_flat(block.data, "co", len(block.data) * 3)))
            for block in mesh.shape_keys.key_blocks]
    return info


def tree_info(tree):
    nodes = sorted((node.name, node.bl_idname, node.parent.name if node.parent else None,
                    tuple(round(v, 1) for v in node.location)) for node in tree.nodes)
    links = sorted((link.from_node.name, link.from_socket.name, link.to_node.name, link.to_socket.name)
                   for link in tree.links)
    defaults = []
    for node in tree.nodes:
        for index, socket in enumerate(node.inputs):
            # Group socket identifiers are renumbered on rebuild: key by position + name.
            key = "%d:%s" % (index, socket.name)
            value = getattr(socket, "default_value", None)
            if isinstance(value, (int, float)):
                defaults.append((node.name, key, round(float(value), ROUND)))
            elif isinstance(value, bpy.types.ID):
                defaults.append((node.name, key, value.name))
            elif value is not None and hasattr(value, "__len__") and not isinstance(value, str):
                defaults.append((node.name, key, tuple(round(float(v), ROUND) for v in value)))
    info = {"nodes": nodes, "links": links,
            "defaults": {"%s|%s" % (node, ident): value for node, ident, value in defaults}}
    interface = getattr(tree, "interface", None)
    if interface is not None:
        info["interface"] = [(item.item_type, item.name, getattr(item, "in_out", None),
                              getattr(item, "socket_type", None)) for item in interface.items_tree]
    for node in tree.nodes:
        ramp = getattr(node, "color_ramp", None)
        if ramp is not None:
            info["ramp_" + node.name] = [(round(e.position, ROUND), tuple(round(c, ROUND) for c in e.color))
                                         for e in ramp.elements] + [ramp.interpolation]
        mapping = getattr(node, "mapping", None)
        if isinstance(mapping, bpy.types.CurveMapping):
            info["curve_" + node.name] = [[tuple(round(v, ROUND) for v in p.location) for p in c.points]
                                          for c in mapping.curves]
    return info


def _fcurves(idb):
    data = getattr(idb, "animation_data", None)
    if data is None or data.action is None:
        return []
    slot = getattr(data, "action_slot", None)
    curves = None
    if slot is not None:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(data.action, slot)
        curves = list(bag.fcurves) if bag else []
    else:
        curves = list(data.action.fcurves)
    return sorted((curve.data_path, curve.array_index, len(curve.keyframe_points),
                   _digest(_flat(curve.keyframe_points, "co", len(curve.keyframe_points) * 2)))
                  for curve in curves)


def object_info(obj, depsgraph):
    info = {
        "type": obj.type,
        "parent": obj.parent.name if obj.parent else None,
        "parent_type": obj.parent_type,
        "parent_vertices": tuple(obj.parent_vertices) if obj.parent_type in ("VERTEX", "VERTEX_3") else None,
        "empty": (obj.empty_display_type, round(obj.empty_display_size, ROUND),
                  obj.data.name if obj.type == "EMPTY" and obj.data else None) if obj.type == "EMPTY" else None,
        "matrix_world": _matrix(obj.matrix_world),
        "collections": sorted(c.name if c.name else "<root>" for c in obj.users_collection),
        "modifiers": [(m.name, m.type, m.show_render, tuple(m.vertex_indices) if m.type == "HOOK" else None)
                      for m in obj.modifiers],
        "constraints": [(c.name, c.type, getattr(getattr(c, "target", None), "name", None),
                         round(c.influence, ROUND), _matrix(c.inverse_matrix) if hasattr(c, "inverse_matrix") else None)
                        for c in obj.constraints],
        "vertex_groups": [(g.name, g.lock_weight) for g in obj.vertex_groups],
        "material_slots": [(s.link, s.material.name if s.material else None) for s in obj.material_slots],
        "custom": {k: (v.to_list() if hasattr(v, "to_list") else v) for k, v in obj.items()
                   if not k.startswith("_")},
        "hidden": obj.hide_get(),
        "hide_render": obj.hide_render,
        "display_type": obj.display_type,
        "pass_index": obj.pass_index,
        "instance": obj.instance_collection.name if obj.instance_collection else None,
        "animation": _fcurves(obj),
    }
    if obj.type == "MESH":
        info["mesh"] = mesh_info(obj.data)
        weights = []
        for vertex in obj.data.vertices:
            for element in vertex.groups:
                weights.append((vertex.index, obj.vertex_groups[element.group].name, round(element.weight, ROUND)))
        info["weights"] = _digest(sorted(weights))
    if obj.type in {"MESH", "CURVE", "FONT", "META", "SURFACE"}:
        evaluated = obj.evaluated_get(depsgraph)
        try:
            mesh = evaluated.to_mesh()
            info["evaluated"] = (len(mesh.vertices), len(mesh.polygons),
                                 _digest(sorted(round(c, 3) for v in mesh.vertices for c in v.co)))
            info["evaluated_materials"] = sorted({mesh.materials[p.material_index].name
                                                  for p in mesh.polygons
                                                  if p.material_index < len(mesh.materials)
                                                  and mesh.materials[p.material_index]})
            evaluated.to_mesh_clear()
        except RuntimeError:
            info["evaluated"] = None
    if obj.type in {"CURVE", "FONT"}:
        data = obj.data
        info["curve"] = {"bevel_object": data.bevel_object.name if getattr(data, "bevel_object", None) else None,
                         "splines": [(s.type, len(s.points), len(s.bezier_points), s.use_cyclic_u)
                                     for s in data.splines],
                         "body": getattr(data, "body", None),
                         "materials": [m.name for m in data.materials if m]}
    if obj.type == "ARMATURE":
        info["bones"] = [(b.name, b.parent.name if b.parent else None, _matrix(b.matrix_local), b.use_deform,
                          b.use_connect, [c.name for c in b.collections]) for b in obj.data.bones]
        info["pose"] = [(p.name, _matrix(p.matrix_basis), [(c.type, c.influence) for c in p.constraints],
                         {k: v for k, v in p.items()}) for p in obj.pose.bones]
    if obj.type == "LIGHT":
        info["light"] = (obj.data.type, round(obj.data.energy, ROUND), tuple(round(c, ROUND) for c in obj.data.color),
                         round(obj.data.spot_size, ROUND), _fcurves(obj.data))
    if obj.type == "CAMERA":
        info["camera"] = (round(obj.data.lens, ROUND), obj.data.dof.use_dof,
                          obj.data.dof.focus_object.name if obj.data.dof.focus_object else None,
                          round(obj.data.dof.aperture_fstop, ROUND))
    if obj.type == "SPEAKER":
        info["speaker"] = (round(obj.data.volume, ROUND), round(obj.data.pitch, ROUND))
    if obj.type == "LIGHT_PROBE":
        info["probe"] = (obj.data.type, round(obj.data.influence_distance, ROUND))
    if obj.type == "LATTICE":
        info["lattice"] = (obj.data.points_u, obj.data.interpolation_type_u,
                           _digest(_flat(obj.data.points, "co_deform", len(obj.data.points) * 3)))
    if obj.type == "META":
        info["meta"] = [(e.type, round(e.radius, ROUND), tuple(round(c, ROUND) for c in e.co)) for e in obj.data.elements]
    return info


def snapshot(scene=None):
    scene = scene or bpy.context.scene
    scene.frame_set(scene.frame_current)  # evaluate animation before reading values
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objects = {obj.name: object_info(obj, depsgraph) for obj in scene.objects}
    materials = {}
    for material in bpy.data.materials:
        if material.users == 0:
            continue
        entry = {"diffuse": tuple(round(c, ROUND) for c in material.diffuse_color),
                 "roughness": round(material.roughness, ROUND)}
        if material.node_tree is not None:
            entry["tree"] = tree_info(material.node_tree)
        materials[material.name] = entry
    groups = {group.name: tree_info(group) for group in bpy.data.node_groups if group.users}
    collections = {c.name: (sorted(o.name for o in c.objects), sorted(ch.name for ch in c.children), c.color_tag,
                            tuple(round(v, ROUND) for v in c.instance_offset))
                   for c in bpy.data.collections}
    images = {image.name: (image.source, tuple(image.size), image.packed_file is not None)
              for image in bpy.data.images if image.users}
    world = None
    if scene.world is not None and scene.world.node_tree is not None:
        world = tree_info(scene.world.node_tree)
    return {"objects": objects, "materials": materials, "node_groups": groups,
            "collections": collections, "images": images, "world": world}


def compare(expected, actual, path=""):
    """Return a list of human readable differences."""
    problems = []
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in expected:
            if key not in actual:
                problems.append("%s/%s missing" % (path, key))
            else:
                problems += compare(expected[key], actual[key], "%s/%s" % (path, key))
        for key in actual:
            if key not in expected:
                problems.append("%s/%s unexpected" % (path, key))
    elif expected != actual:
        problems.append("%s: expected %r, got %r" % (path, _short(expected), _short(actual)))
    return problems


def _short(value):
    text = repr(value)
    return text if len(text) < 300 else text[:300] + "..."
