"""Runtime helpers that are embedded into every generated recreation script.

Everything between the BEGIN and END markers is copied verbatim into the
generated file, so this code must only depend on the Python standard library
and ``bpy``. It is kept as a real module (instead of a string) so it can be
linted, imported and unit tested like any other code.

All helpers are tolerant: a property that does not exist in the Blender
version running the script is logged as a warning instead of aborting, which
keeps scripts portable between Blender releases.
"""

# OBJREC-RUNTIME-BEGIN
import array
import base64
import os
import sys
import tempfile
import traceback
import zlib

import bpy
from mathutils import Matrix

# bpy.data collection name -> {original name: recreated datablock}
R = {}
# skipped: settings this Blender version does not have (script made in a newer one)
LOG = {"warnings": [], "errors": [], "skipped": []}
SCENE_ROOT = "__SCENE_ROOT__"
_ROOT_CACHE = {}


# --------------------------------------------------------------------------
# Generic helpers
# --------------------------------------------------------------------------

def _warn(message):
    LOG["warnings"].append(message)
    if SETTINGS.get("verbose"):
        print("[Object Recreator] warning:", message)


def _label(owner):
    name = getattr(owner, "name", None)
    return name if isinstance(name, str) else type(owner).__name__


def _reg(kind, key, idb):
    R.setdefault(kind, {})[key] = idb
    return idb


def _ref(kind, key):
    """Return the recreated datablock, or an existing one with that name."""
    if key is None:
        return None
    if key == SCENE_ROOT and kind == "collections":
        return _root_collection()
    idb = R.get(kind, {}).get(key)
    if idb is None:
        collection = getattr(bpy.data, kind, None)
        if collection is not None:
            idb = collection.get(key)
    return idb


def _A(typecode, data):
    """Decode an array packed as zlib-compressed base85 (little endian).

    In the Packed format ``data`` is instead the index of a raw block in
    ``_BLOBS``, which the plain part of the script unpacked.
    """
    values = array.array(typecode)
    if isinstance(data, int):
        values.frombytes(_BLOBS[data])
    else:
        values.frombytes(zlib.decompress(base64.b85decode(data)))
    if sys.byteorder != "little":
        values.byteswap()
    return values


def _set(owner, attr, value):
    try:
        setattr(owner, attr, value)
        return True
    except AttributeError as exc:
        if not hasattr(owner, attr):  # made in a newer Blender
            LOG["skipped"].append("%s.%s" % (_label(owner), attr))
        else:
            _warn("%s.%s: %s" % (_label(owner), attr, exc))
        return False
    except Exception as exc:  # invalid value in this Blender
        _warn("%s.%s: %s" % (_label(owner), attr, exc))
        return False


def _props(owner, values):
    if owner is None:
        return
    for attr, value in values.items():
        _set(owner, attr, value)


def _idprops(owner, values):
    for key, value in values.items():
        try:
            owner[key] = value
        except Exception as exc:
            _warn("%s[%r]: %s" % (_label(owner), key, exc))


def _step(label, function):
    try:
        function()
    except Exception:
        LOG["errors"].append("%s:\n%s" % (label, traceback.format_exc()))
        print("[Object Recreator] error in", label)
        traceback.print_exc()


def _matrices_last(owner, values):
    """Set matrix values again after everything else.

    Assigning a target (hook object, child-of target) makes Blender recompute
    these matrices from not yet evaluated transforms, overwriting them.
    """
    for attr, value in values.items():
        if isinstance(value, Matrix):
            _set(owner, attr, value)


def _tuples(flat, size):
    return [tuple(flat[i:i + size]) for i in range(0, len(flat), size)]


# --------------------------------------------------------------------------
# Scene / collections
# --------------------------------------------------------------------------

def _root_collection():
    if "root" in _ROOT_CACHE:
        return _ROOT_CACHE["root"]
    scene = bpy.context.scene
    mode = SETTINGS.get("collection_mode", "KEEP")
    if mode == "NEW":
        root = bpy.data.collections.new(SETTINGS.get("new_collection_name") or "Recreated")
        scene.collection.children.link(root)
    elif mode == "ACTIVE":
        layer_collection = bpy.context.view_layer.active_layer_collection
        root = layer_collection.collection if layer_collection else scene.collection
    else:
        root = scene.collection
    _ROOT_CACHE["root"] = root
    return root


def _clear_scene():
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    def remove_children(collection):
        for child in list(collection.children):
            remove_children(child)
            collection.children.unlink(child)
            if child.users == 0:
                bpy.data.collections.remove(child)

    remove_children(scene.collection)


def _collection(key, name, parent_keys, props):
    if key == SCENE_ROOT:
        return _root_collection()
    collection = bpy.data.collections.new(name)
    _reg("collections", key, collection)
    _props(collection, props)
    return collection


def _collection_parents(key, parent_keys):
    collection = _ref("collections", key)
    for parent_key in parent_keys:
        parent = _ref("collections", parent_key)
        if parent is not None and collection.name not in parent.children:
            try:
                parent.children.link(collection)
            except Exception as exc:
                _warn("link collection %s: %s" % (collection.name, exc))


# --------------------------------------------------------------------------
# Images, fonts, textures
# --------------------------------------------------------------------------

def _image_file(key, name, filepath, props):
    image = None
    path = bpy.path.abspath(filepath) if filepath else ""
    if path and os.path.isfile(path):
        try:
            image = bpy.data.images.load(path, check_existing=True)
        except Exception as exc:
            _warn("load image %s: %s" % (path, exc))
    if image is None:
        image = bpy.data.images.new(name, 1, 1)
        image.source = "FILE"
        image.filepath = filepath or ""
        _warn("image %r not found at %r, created a placeholder" % (name, filepath))
    image.name = name
    _image_settings(image, props)
    return _reg("images", key, image)


def _image_embedded(key, name, extension, data, props):
    raw = zlib.decompress(base64.b85decode(data))
    handle, path = tempfile.mkstemp(suffix=extension or ".png")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(raw)
        image = bpy.data.images.load(path)
        image.pack()
        image.filepath = "//" + name + (extension or ".png")
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    image.name = name
    _image_settings(image, props)
    return _reg("images", key, image)


def _image_generated(key, name, width, height, alpha, float_buffer, props):
    image = bpy.data.images.new(name, width, height, alpha=alpha, float_buffer=float_buffer)
    _image_settings(image, props)
    return _reg("images", key, image)


def _image_settings(image, props):
    props = dict(props)
    colorspace = props.pop("colorspace", None)
    if colorspace:
        try:
            image.colorspace_settings.name = colorspace
        except Exception as exc:
            _warn("image %s colorspace: %s" % (image.name, exc))
    _props(image, props)


def _font(key, name, filepath):
    font = None
    path = bpy.path.abspath(filepath) if filepath else ""
    if path and os.path.isfile(path):
        try:
            font = bpy.data.fonts.load(path, check_existing=True)
        except Exception as exc:
            _warn("load font %s: %s" % (path, exc))
    if font is None:
        font = bpy.data.fonts.get(name)
    if font is not None:
        _reg("fonts", key, font)
    return font


# --------------------------------------------------------------------------
# Node trees
# --------------------------------------------------------------------------

def _node_tree(key, name, bl_idname):
    tree = bpy.data.node_groups.new(name, bl_idname)
    return _reg("node_groups", key, tree)


def _tree_of(owner):
    """Return the node tree of a material/world, enabling nodes if needed."""
    tree = getattr(owner, "node_tree", None)
    if tree is None and hasattr(owner, "use_nodes"):
        owner.use_nodes = True
        tree = owner.node_tree
    return tree


def _iface(tree, items):
    interface = getattr(tree, "interface", None)
    if interface is None:
        _warn("node tree %s has no interface API" % tree.name)
        return
    interface.clear()
    created = []
    for item in items:
        kind, name, in_out, socket_type, parent_index, props = item
        parent = created[parent_index] if parent_index is not None else None
        made = None
        try:
            if kind == "PANEL":
                made = interface.new_panel(name)
            else:
                made = interface.new_socket(name, in_out=in_out, socket_type=socket_type)
        except Exception as exc:
            _warn("interface %s.%s: %s" % (tree.name, name, exc))
        if made is not None and parent is not None:
            try:
                interface.move_to_parent(made, parent, len(parent.interface_items))
            except Exception as exc:
                _warn("interface parent %s.%s: %s" % (tree.name, name, exc))
        if made is not None:
            _props(made, props)
        created.append(made)


def _node(tree, bl_idname, name, label, props):
    try:
        node = tree.nodes.new(bl_idname)
    except Exception as exc:
        _warn("node %s (%s) in %s: %s" % (name, bl_idname, tree.name, exc))
        node = tree.nodes.new("NodeReroute")
    node.name = name
    if label:
        node.label = label
    _props(node, props)
    return node


def _place(node, parent, location, width):
    if node is None:
        return
    if parent is not None:
        _set(node, "parent", parent)
    _set(node, "location", location)
    if width:
        _set(node, "width", width)


def _items(collection, items):
    """Recreate a node's dynamic item list (repeat/bake/capture/menu items...)."""
    try:
        collection.clear()
    except Exception:
        pass
    for values in items:
        values = dict(values)
        name = values.pop("name", "")
        item_type = values.pop("socket_type", None) or values.pop("data_type", None)
        made = None
        attempts = []
        if item_type is not None:
            attempts.append((item_type, name))
        attempts += [(name,), ()]
        for args in attempts:
            try:
                made = collection.new(*args)
                break
            except Exception:
                continue
        if made is None:
            _warn("could not add item %r" % name)
            continue
        if name and getattr(made, "name", name) != name:
            _set(made, "name", name)
        _props(made, values)


def _pair(input_node, output_node):
    try:
        input_node.pair_with_output(output_node)
    except Exception as exc:
        _warn("pair %s -> %s: %s" % (input_node.name, output_node.name, exc))


def _sock(sockets, identifier, index, name):
    if 0 <= index < len(sockets):
        socket = sockets[index]
        if socket.identifier == identifier or socket.name == name:
            return socket
    for socket in sockets:
        if socket.identifier == identifier:
            return socket
    for socket in sockets:
        if socket.name == name:
            return socket
    return None


def _defaults(node, inputs, outputs):
    for sockets, entries in ((node.inputs, inputs), (node.outputs, outputs)):
        for identifier, index, name, value, hide in entries:
            socket = _sock(sockets, identifier, index, name)
            if socket is None:
                _warn("socket %s.%s not found" % (node.name, name))
                continue
            if value is not None and hasattr(socket, "default_value"):
                try:
                    socket.default_value = value
                except Exception as exc:
                    _warn("socket %s.%s: %s" % (node.name, name, exc))
            if hide:
                _set(socket, "hide", True)


def _link(tree, from_node, from_id, from_index, from_name, to_node, to_id, to_index, to_name):
    if from_node is None or to_node is None:
        return
    out_socket = _sock(from_node.outputs, from_id, from_index, from_name)
    in_socket = _sock(to_node.inputs, to_id, to_index, to_name)
    if out_socket is None or in_socket is None:
        _warn("link %s.%s -> %s.%s skipped" % (from_node.name, from_name, to_node.name, to_name))
        return
    try:
        tree.links.new(out_socket, in_socket)
    except Exception as exc:
        _warn("link %s -> %s: %s" % (from_node.name, to_node.name, exc))


def _ramp(ramp, props, elements):
    _props(ramp, props)
    stops = ramp.elements
    while len(stops) > max(1, len(elements)):
        stops.remove(stops[-1])
    while len(stops) < len(elements):
        stops.new(0.0)
    for stop, (position, color) in zip(stops, elements):
        stop.position = position
        stop.color = color


def _curve_map(mapping, props, curves):
    _props(mapping, props)
    for curve, points in zip(mapping.curves, curves):
        while len(curve.points) > 2:
            curve.points.remove(curve.points[-1])
        while len(curve.points) < len(points):
            curve.points.new(0.0, 0.0)
        for point, (location, handle_type) in zip(curve.points, points):
            point.location = location
            _set(point, "handle_type", handle_type)
    try:
        mapping.update()
    except Exception:
        pass


# --------------------------------------------------------------------------
# Meshes
# --------------------------------------------------------------------------

_ATTR_VALUE_KEY = {
    "FLOAT": "value", "INT": "value", "INT8": "value", "BOOLEAN": "value",
    "FLOAT_VECTOR": "vector", "FLOAT2": "vector", "FLOAT_COLOR": "color",
    "BYTE_COLOR": "color_srgb", "INT32_2D": "value", "INT16_2D": "value",
    "QUATERNION": "value", "FLOAT4X4": "value",
}


def _mesh(key, name, positions, edges, corner_verts, corner_edges, face_starts):
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(positions) // 3)
    mesh.vertices.foreach_set("co", positions)
    mesh.edges.add(len(edges) // 2)
    mesh.edges.foreach_set("vertices", edges)
    mesh.loops.add(len(corner_verts))
    mesh.loops.foreach_set("vertex_index", corner_verts)
    if len(corner_edges) == len(corner_verts):
        mesh.loops.foreach_set("edge_index", corner_edges)
    mesh.polygons.add(len(face_starts))
    mesh.polygons.foreach_set("loop_start", face_starts)
    mesh.update(calc_edges=len(corner_edges) != len(corner_verts))
    if mesh.validate(verbose=False):
        _warn("mesh %s needed repairs while rebuilding" % name)
    return _reg("meshes", key, mesh)


def _attr(mesh, name, domain, data_type, data):
    attribute = mesh.attributes.get(name)
    if attribute is not None and (attribute.domain != domain or attribute.data_type != data_type):
        try:
            mesh.attributes.remove(attribute)
        except Exception:
            pass
        attribute = None
    if attribute is None:
        try:
            attribute = mesh.attributes.new(name, data_type, domain)
        except Exception as exc:
            _warn("attribute %s.%s: %s" % (mesh.name, name, exc))
            return None
    key = _ATTR_VALUE_KEY.get(data_type, "value")
    if data_type == "BYTE_COLOR" and not hasattr(attribute.data[0] if len(attribute.data) else None, "color_srgb"):
        key = "color"
    try:
        attribute.data.foreach_set(key, data)
    except Exception as exc:
        _warn("attribute data %s.%s: %s" % (mesh.name, name, exc))
    return attribute


def _edge_flags(mesh, prop, data):
    try:
        mesh.edges.foreach_set(prop, data)
    except Exception as exc:
        _warn("edges %s.%s: %s" % (mesh.name, prop, exc))


def _uv(mesh, name, data, active, active_render):
    layer = mesh.uv_layers.get(name) or mesh.uv_layers.new(name=name, do_init=False)
    if layer is None:
        _warn("mesh %s: could not add UV map %s" % (mesh.name, name))
        return
    layer.data.foreach_set("uv", data)
    if active:
        mesh.uv_layers.active = layer
    if active_render:
        _set(layer, "active_render", True)


def _color_roles(mesh, active, render):
    attributes = mesh.color_attributes
    if active and active in attributes:
        _set(attributes, "active_color_name", active)
    if render and render in attributes:
        for index, attribute in enumerate(attributes):
            if attribute.name == render:
                _set(attributes, "render_color_index", index)


def _normals(mesh, data):
    try:
        mesh.normals_split_custom_set(_tuples(data, 3))
    except Exception as exc:
        _warn("custom normals %s: %s" % (mesh.name, exc))


def _mats(data, keys):
    for key in keys:
        data.materials.append(_ref("materials", key) if key else None)


def _vgroups(obj, groups):
    for name, props, indices, weights in groups:
        group = obj.vertex_groups.new(name=name)
        _props(group, props)
        by_weight = {}
        for index, weight in zip(indices, weights):
            by_weight.setdefault(weight, []).append(index)
        for weight, members in by_weight.items():
            group.add(members, weight, "REPLACE")


def _shape_keys(obj, key_props, keys):
    for name, props, positions in keys:
        block = obj.shape_key_add(name=name, from_mix=False)
        block.data.foreach_set("co", positions)
        relative = props.pop("relative_key", None) if isinstance(props, dict) else None
        _props(block, props)
        if relative:
            block_relative = obj.data.shape_keys.key_blocks.get(relative)
            if block_relative is not None:
                block.relative_key = block_relative
    if obj.data.shape_keys is not None:
        _props(obj.data.shape_keys, key_props)


# --------------------------------------------------------------------------
# Curves, text, metaballs, lattices
# --------------------------------------------------------------------------

def _spline(curve, spline_type, props, points):
    spline = curve.splines.new(spline_type)
    count = len(points.get("co", ())) // (3 if spline_type == "BEZIER" else 4)
    if spline_type == "BEZIER":
        spline.bezier_points.add(count - len(spline.bezier_points))
        elements = spline.bezier_points
        for attr in ("co", "handle_left", "handle_right", "radius", "tilt", "weight_softbody"):
            if attr in points:
                elements.foreach_set(attr, points[attr])
        for point, left, right in zip(elements, points.get("handle_left_type", ()), points.get("handle_right_type", ())):
            point.handle_left_type = left
            point.handle_right_type = right
    else:
        spline.points.add(count - len(spline.points))
        for attr in ("co", "radius", "tilt", "weight_softbody", "weight"):
            if attr in points:
                try:
                    spline.points.foreach_set(attr, points[attr])
                except Exception as exc:
                    _warn("spline %s: %s" % (attr, exc))
    _props(spline, props)
    return spline


def _text_formats(curve, formats):
    for index, props in formats:
        if index < len(curve.body_format):
            _props(curve.body_format[index], props)


def _meta_elements(meta, elements):
    for element_type, props in elements:
        element = meta.elements.new(type=element_type)
        _props(element, props)


def _lattice_points(lattice, positions, weights):
    lattice.points.foreach_set("co_deform", positions)
    if weights is not None:
        lattice.points.foreach_set("weight_softbody", weights)


# --------------------------------------------------------------------------
# Objects
# --------------------------------------------------------------------------

def _object(key, name, data, collection_keys):
    image = data if isinstance(data, bpy.types.Image) else None
    obj = bpy.data.objects.new(name, None if image else data)
    if image is not None:  # image empties get their image after creation
        obj.empty_display_type = "IMAGE"
        obj.data = image
    _reg("objects", key, obj)
    linked = False
    for collection_key in collection_keys:
        collection = _ref("collections", collection_key)
        if collection is not None and obj.name not in collection.objects:
            collection.objects.link(obj)
            linked = True
    if not linked:
        _root_collection().objects.link(obj)
    return obj


def _transform(obj, rotation_mode, location, rotation, scale):
    obj.rotation_mode = rotation_mode
    obj.location = location
    if rotation_mode == "QUATERNION":
        obj.rotation_quaternion = rotation
    elif rotation_mode == "AXIS_ANGLE":
        obj.rotation_axis_angle = rotation
    else:
        obj.rotation_euler = rotation
    obj.scale = scale


def _parent(obj, parent, parent_type, parent_bone, parent_inverse):
    if parent is None:
        return
    obj.parent = parent
    _set(obj, "parent_type", parent_type)
    if parent_bone:
        _set(obj, "parent_bone", parent_bone)
    obj.matrix_parent_inverse = Matrix(parent_inverse)


def _parent_vertices(obj, indices):
    try:
        obj.parent_vertices = indices
    except Exception as exc:
        _warn("parent vertices %s: %s" % (obj.name, exc))


def _obj_mats(obj, slots):
    for index, (link, key) in enumerate(slots):
        if index >= len(obj.material_slots):
            break
        slot = obj.material_slots[index]
        _set(slot, "link", link)
        if link == "OBJECT":
            slot.material = _ref("materials", key) if key else None


def _modifier(obj, name, modifier_type, props):
    try:
        modifier = obj.modifiers.new(name, modifier_type)
    except Exception as exc:
        _warn("modifier %s on %s: %s" % (name, obj.name, exc))
        return None
    if modifier is None:
        _warn("modifier %s (%s) not supported on %s" % (name, modifier_type, obj.name))
        return None
    _props(modifier, props)
    _matrices_last(modifier, props)
    return modifier


def _gn_inputs(modifier, inputs, outputs):
    """Set geometry nodes modifier inputs by interface position.

    Socket identifiers are regenerated when the node group interface is
    rebuilt, so the generated script stores the input position instead.
    """
    tree = getattr(modifier, "node_group", None)
    if modifier is None or tree is None:
        return
    sockets = {"INPUT": [], "OUTPUT": []}
    for item in tree.interface.items_tree:
        if item.item_type == "SOCKET":
            sockets[item.in_out].append(item)
    for position, value, use_attribute, attribute_name in inputs:
        if position >= len(sockets["INPUT"]):
            continue
        identifier = sockets["INPUT"][position].identifier
        for suffix, entry in (("", value), ("_use_attribute", use_attribute), ("_attribute_name", attribute_name)):
            if entry is None:
                continue
            try:
                modifier[identifier + suffix] = entry
            except Exception as exc:
                _warn("modifier input %s%s: %s" % (identifier, suffix, exc))
    for position, attribute_name in outputs:
        if position < len(sockets["OUTPUT"]) and attribute_name is not None:
            try:
                modifier[sockets["OUTPUT"][position].identifier + "_attribute_name"] = attribute_name
            except Exception as exc:
                _warn("modifier output attribute: %s" % exc)
    try:
        modifier.node_group.interface_update(bpy.context)
    except Exception:
        pass
    obj = modifier.id_data
    obj.update_tag()


def _hook_vertices(modifier, indices):
    if modifier is not None and indices:
        try:
            modifier.vertex_indices_set(indices)
        except Exception as exc:
            _warn("hook vertices: %s" % exc)


def _constraint(owner, name, constraint_type, props, targets):
    try:
        constraint = owner.constraints.new(constraint_type)
    except Exception as exc:
        _warn("constraint %s: %s" % (name, exc))
        return None
    constraint.name = name
    _props(constraint, props)
    for target_props in targets or ():
        target = constraint.targets.new()
        _props(target, target_props)
    _matrices_last(constraint, props)
    return constraint


# --------------------------------------------------------------------------
# Armatures
# --------------------------------------------------------------------------

def _bones(obj, collections, bones):
    """Create edit bones. Needs a short trip into edit mode."""
    armature = obj.data
    view_layer = bpy.context.view_layer
    view_layer.update()
    previous = view_layer.objects.active
    hidden = obj.hide_get() if obj.name in view_layer.objects else False
    if obj.name not in view_layer.objects:
        _root_collection().objects.link(obj)
    obj.hide_set(False)
    view_layer.objects.active = obj
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for name, parent_name, props in collections:
        try:
            parent = armature.collections_all.get(parent_name) if parent_name else None
            bone_collection = armature.collections.new(name, parent=parent)
            _props(bone_collection, props)
        except Exception as exc:
            _warn("bone collection %s: %s" % (name, exc))
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        edit_bones = armature.edit_bones
        for name, head, tail, roll, props, collection_names in bones:
            bone = edit_bones.new(name)
            bone.head = head
            bone.tail = tail
            bone.roll = roll
            for collection_name in collection_names:
                bone_collection = armature.collections_all.get(collection_name)
                if bone_collection is not None:
                    bone_collection.assign(bone)
        for name, head, tail, roll, props, collection_names in bones:
            bone = edit_bones[name]
            props = dict(props)
            parent_name = props.pop("parent", None)
            if parent_name:
                bone.parent = edit_bones.get(parent_name)
            _props(bone, props)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        view_layer.objects.active = previous
        obj.hide_set(hidden)


def _pose(obj, bones):
    for name, rotation_mode, location, rotation, scale, props, custom in bones:
        pose_bone = obj.pose.bones.get(name)
        if pose_bone is None:
            continue
        pose_bone.rotation_mode = rotation_mode
        pose_bone.location = location
        if rotation_mode == "QUATERNION":
            pose_bone.rotation_quaternion = rotation
        elif rotation_mode == "AXIS_ANGLE":
            pose_bone.rotation_axis_angle = rotation
        else:
            pose_bone.rotation_euler = rotation
        pose_bone.scale = scale
        _props(pose_bone, props)
        _idprops(pose_bone, custom)


# --------------------------------------------------------------------------
# Animation
# --------------------------------------------------------------------------

def _fcurve(action, idb, data_path, index, group):
    if hasattr(action, "fcurve_ensure_for_datablock"):
        for kwargs in ({"index": index, "group_name": group}, {"index": index}):
            try:
                return action.fcurve_ensure_for_datablock(idb, data_path, **kwargs)
            except TypeError:
                continue
    curves = action.fcurves
    existing = curves.find(data_path, index=index)
    if existing is not None:
        return existing
    return curves.new(data_path, index=index, action_group=group or "")


def _anim(idb, action_name, action_props, curves):
    data = idb.animation_data_create()
    action = bpy.data.actions.new(action_name)
    _reg("actions", action_name, action)
    data.action = action
    for data_path, index, group, props, keys in curves:
        try:
            fcurve = _fcurve(action, idb, data_path, index, group)
        except Exception as exc:
            _warn("fcurve %s[%d]: %s" % (data_path, index, exc))
            continue
        count = len(keys["co"]) // 2
        points = fcurve.keyframe_points
        points.add(count - len(points))
        for attr in ("co", "handle_left", "handle_right"):
            points.foreach_set(attr, keys[attr])
        for attr in ("interpolation", "handle_left_type", "handle_right_type", "easing"):
            values = keys.get(attr)
            if not values:
                continue
            if isinstance(values, str):  # same value for every key
                values = [values] * len(points)
            for point, value in zip(points, values):
                _set(point, attr, value)
        _props(fcurve, props)
        fcurve.update()
    _props(action, action_props)
    return action


# --------------------------------------------------------------------------
# Script entry
# --------------------------------------------------------------------------

def _begin():
    if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception:
            pass
    if SETTINGS.get("clear_scene"):
        _clear_scene()


def _finish():
    created = R.get("objects", {})
    if SETTINGS.get("select_result") and created:
        view_layer = bpy.context.view_layer
        view_layer.update()  # new objects show up in the view layer lazily
        for obj in view_layer.objects:
            obj.select_set(False)
        for obj in created.values():
            if obj.name in view_layer.objects and obj.visible_get():
                obj.select_set(True)
                view_layer.objects.active = obj
    print("[Object Recreator] recreated %d objects (%d warnings, %d errors)" % (
        len(created), len(LOG["warnings"]), len(LOG["errors"])))
    if LOG["skipped"]:
        print("  %d setting(s) from a newer Blender version were skipped" % len(LOG["skipped"]))
    if LOG["warnings"] and not SETTINGS.get("verbose"):
        print("  set SETTINGS['verbose'] = True to list the warnings")
    save_path = None
    if "--" in sys.argv:
        extra = sys.argv[sys.argv.index("--") + 1:]
        save_path = next((arg for arg in extra if arg.lower().endswith(".blend")), None)
    if save_path:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(save_path))
        print("[Object Recreator] saved", save_path)
    return LOG
# OBJREC-RUNTIME-END

# Defaults so this module can be imported on its own (tests, linting).
SETTINGS = {}
