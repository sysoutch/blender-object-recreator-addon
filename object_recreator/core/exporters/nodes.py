"""Node trees: shader materials, worlds and node groups (shader + geometry nodes)."""

import bpy

from ..rna import dump

NODE_SKIP = frozenset({
    "location", "location_absolute", "width", "height", "dimensions", "parent",
    "select", "inputs", "outputs", "internal_links", "type", "color_ramp",
    "mapping", "image_user", "texture_mapping", "color_mapping", "paired_output",
    "is_active_output_by_user",
})
# Collections on nodes that are not dynamic item lists.
NODE_FIXED_COLLECTIONS = frozenset({"inputs", "outputs", "internal_links"})
ITEM_SKIP = frozenset({"name", "socket_type", "data_type", "color", "index", "identifier"})
TREE_SKIP = frozenset({"interface", "nodes", "links", "type", "animation_data", "grease_pencil",
                       "view_center", "bl_use_group_interface"})
INTERFACE_SKIP = frozenset({
    "name", "in_out", "socket_type", "item_type", "parent", "position", "index",
    "identifier", "bl_socket_idname", "interface_items", "persistent_uid",
})
MATERIAL_SKIP = frozenset({
    "node_tree", "use_nodes", "blend_method", "shadow_method", "paint_active_slot",
    "paint_clone_slot", "texture_paint_images", "texture_paint_slots", "grease_pencil",
    "animation_data",
})
WORLD_SKIP = frozenset({"node_tree", "use_nodes", "animation_data", "light_settings", "mist_settings"})
VIRTUAL_SOCKET = "NodeSocketVirtual"


# ---- interfaces -----------------------------------------------------------------

def write_interfaces(ctx):
    trees = [tree for tree in ctx.export.sorted_node_groups() if getattr(tree, "interface", None)]
    if not trees:
        return
    w = ctx.w
    w.begin_step("Node group interfaces", "node_group_interfaces")
    for tree in trees:
        items = list(tree.interface.items_tree)
        index_of = {item.as_pointer(): index for index, item in enumerate(items)}
        w.line("_iface(_ref('node_groups', %r), [" % ctx.key(tree))
        w.depth += 1
        for item in items:
            parent = getattr(item, "parent", None)
            parent_index = index_of.get(parent.as_pointer()) if parent is not None else None
            props = ctx.dict_code(dump(item, ctx, skip=INTERFACE_SKIP))
            if item.item_type == "PANEL":
                w.line("('PANEL', %r, None, None, %r, %s)," % (item.name, parent_index, props))
            else:
                w.line("('SOCKET', %r, %r, %r, %r, %s)," % (
                    item.name, item.in_out, item.socket_type, parent_index, props))
        w.depth -= 1
        w.line("])")
    w.end_step()


# ---- contents -----------------------------------------------------------------------

def write_tree_contents(ctx):
    export = ctx.export
    for tree in export.sorted_node_groups():
        ctx.w.begin_step("Node group %s" % tree.name, "node_group_" + tree.name)
        ctx.w.line("tree = _ref('node_groups', %r)" % ctx.key(tree))
        ctx.w.line("_props(tree, %s)" % ctx.dict_code(dump(tree, ctx, skip=TREE_SKIP)))
        _write_nodes(ctx, tree)
        ctx.w.end_step()
    for material in export.materials.values():
        _write_material(ctx, material)
    for world in export.worlds.values():
        _write_world(ctx, world)


def _write_material(ctx, material):
    w = ctx.w
    w.begin_step("Material %s" % material.name, "material_" + material.name)
    w.line("mat = _ref('materials', %r)" % ctx.key(material))
    w.line("_props(mat, %s)" % ctx.dict_code(dump(material, ctx, skip=MATERIAL_SKIP)))
    uses_nodes = material.node_tree is not None and getattr(material, "use_nodes", True)
    if uses_nodes and ctx.options.node_trees:
        w.line("tree = _tree_of(mat)")
        _write_nodes(ctx, material.node_tree)
    w.end_step()


def _write_world(ctx, world):
    w = ctx.w
    w.begin_step("World %s" % world.name, "world_" + world.name)
    w.line("world = _ref('worlds', %r)" % ctx.key(world))
    w.line("_props(world, %s)" % ctx.dict_code(dump(world, ctx, skip=WORLD_SKIP)))
    for nested in ("light_settings", "mist_settings"):
        struct = getattr(world, nested, None)
        if struct is not None:
            w.line("_props(world.%s, %s)" % (nested, ctx.dict_code(dump(struct, ctx))))
    if world.node_tree is not None and ctx.options.node_trees:
        w.line("tree = _tree_of(world)")
        _write_nodes(ctx, world.node_tree)
    w.line("bpy.context.scene.world = world")
    w.end_step()


def _write_nodes(ctx, tree):
    w = ctx.w
    nodes = list(tree.nodes)
    index_of = {node.as_pointer(): index for index, node in enumerate(nodes)}
    w.line("tree.nodes.clear()")
    w.line("n = {}")
    for index, node in enumerate(nodes):
        props = ctx.dict_code(dump(node, ctx, skip=NODE_SKIP))
        w.line("n[%d] = _node(tree, %r, %r, %r, %s)" % (index, node.bl_idname, node.name, node.label, props))

    # Dynamic socket lists (repeat/simulation/bake/capture/menu/index switch items).
    for index, node in enumerate(nodes):
        for prop in node.bl_rna.properties:
            if prop.type != "COLLECTION" or prop.identifier in NODE_FIXED_COLLECTIONS:
                continue
            items = _dynamic_items(ctx, getattr(node, prop.identifier))
            if items is None:
                continue
            w.line("_items(n[%d].%s, [" % (index, prop.identifier))
            w.depth += 1
            for entry in items:
                w.line(ctx.dict_code(entry) + ",")
            w.depth -= 1
            w.line("])")

    # Zones: pair simulation/repeat/for-each inputs with their outputs.
    for index, node in enumerate(nodes):
        paired = getattr(node, "paired_output", None)
        if paired is not None and paired.as_pointer() in index_of:
            w.line("_pair(n[%d], n[%d])" % (index, index_of[paired.as_pointer()]))

    # Frames first, so children keep their location relative to their frame.
    for index, node in sorted(enumerate(nodes), key=lambda pair: _frame_depth(pair[1])):
        parent = "n[%d]" % index_of[node.parent.as_pointer()] if node.parent is not None else "None"
        width = ctx.v(node.width) if node.bl_idname != "NodeReroute" else "0"
        w.line("_place(n[%d], %s, %s, %s)" % (index, parent, ctx.v(tuple(node.location)), width))

    for index, node in enumerate(nodes):
        base = ctx.baseline(node)
        _write_nested(ctx, index, node, base)
        inputs = _socket_defaults(ctx, node.inputs, _nested(base, "inputs"))
        outputs = _socket_defaults(ctx, node.outputs, _nested(base, "outputs"))
        if inputs or outputs:
            w.line("_defaults(n[%d], [" % index)
            w.depth += 1
            for entry in inputs:
                w.line(entry + ",")
            w.depth -= 1
            w.line("], [")
            w.depth += 1
            for entry in outputs:
                w.line(entry + ",")
            w.depth -= 1
            w.line("])")

    for link in _sorted_links(tree):
        if link.from_socket.bl_idname == VIRTUAL_SOCKET or link.to_socket.bl_idname == VIRTUAL_SOCKET:
            continue
        from_index = _socket_index(link.from_node.outputs, link.from_socket)
        to_index = _socket_index(link.to_node.inputs, link.to_socket)
        w.line("_link(tree, n[%d], %r, %d, %r, n[%d], %r, %d, %r)" % (
            index_of[link.from_node.as_pointer()], link.from_socket.identifier, from_index,
            link.from_socket.name, index_of[link.to_node.as_pointer()], link.to_socket.identifier,
            to_index, link.to_socket.name))
        if getattr(link, "is_muted", False):
            w.line("tree.links[-1].is_muted = True")


def _frame_depth(node):
    depth = 0
    parent = node.parent
    while parent is not None:
        depth += 1
        parent = parent.parent
    return depth


def _dynamic_items(ctx, collection):
    """Return the item dicts of a node's dynamic item list, or None."""
    if not hasattr(collection, "new"):
        return None
    entries = []
    for item in collection:
        entry = []
        name = getattr(item, "name", None)
        if name is not None:
            entry.append(("name", ctx.v(name)))
        for type_attr in ("socket_type", "data_type"):
            value = getattr(item, type_attr, None)
            if isinstance(value, str):
                entry.append((type_attr, ctx.v(value)))
                break
        entry.extend(dump(item, ctx, skip=ITEM_SKIP))
        entries.append(entry)
    return entries


def _write_nested(ctx, index, node, base):
    w = ctx.w
    ramp = getattr(node, "color_ramp", None)
    if isinstance(ramp, bpy.types.ColorRamp):
        elements = [(element.position, tuple(element.color)) for element in ramp.elements]
        w.line("_ramp(n[%d].color_ramp, %s, %s)" % (
            index, ctx.dict_code(dump(ramp, ctx, skip={"elements"}, base=_nested(base, "color_ramp"))),
            ctx.v(elements)))
    mapping = getattr(node, "mapping", None)
    if isinstance(mapping, bpy.types.CurveMapping):
        curves = [[(tuple(point.location), point.handle_type) for point in curve.points]
                  for curve in mapping.curves]
        w.line("_curve_map(n[%d].mapping, %s, %s)" % (
            index, ctx.dict_code(dump(mapping, ctx, skip={"curves"}, base=_nested(base, "mapping"))),
            ctx.v(curves)))
    image_user = getattr(node, "image_user", None)
    if isinstance(image_user, bpy.types.ImageUser):
        props = dump(image_user, ctx, base=_nested(base, "image_user"))
        if props or base is None:
            w.line("_props(n[%d].image_user, %s)" % (index, ctx.dict_code(props)))


def _nested(base, attribute):
    return getattr(base, attribute, None) if base is not None else None


def _socket_code(ctx, socket):
    """``(value code, hidden)`` of a socket; code is "None" without a value."""
    code = "None"
    if hasattr(socket, "default_value"):
        try:
            value = socket.default_value
        except Exception:
            value = None
        if isinstance(value, bpy.types.ID):
            code = ctx.ref(value) or "None"
        elif value is not None:
            try:
                code = ctx.v(value)
            except TypeError:
                code = "None"
    return code, bool(getattr(socket, "hide", False))


def _socket_defaults(ctx, sockets, base_sockets=None):
    """Socket values and hide flags; those equal to the baseline node's are left out."""
    base = {}
    if base_sockets is not None:
        for socket in base_sockets:
            try:
                base[(socket.identifier, socket.bl_idname)] = _socket_code(ctx, socket)
            except Exception:
                continue
    entries = []
    for index, socket in enumerate(sockets):
        if socket.bl_idname == VIRTUAL_SOCKET:
            continue
        code, hide = _socket_code(ctx, socket)
        if code == "None" and not hide:
            continue
        if base.get((socket.identifier, socket.bl_idname)) == (code, hide):
            continue
        entries.append("(%r, %d, %r, %s, %r)" % (socket.identifier, index, socket.name, code, hide))
    return entries


def _socket_index(sockets, target):
    for index, socket in enumerate(sockets):
        if socket == target:
            return index
    return -1


def _sorted_links(tree):
    """Links in creation order; multi-input sockets keep their input order."""
    links = list(tree.links)
    return sorted(links, key=lambda link: getattr(link, "multi_input_sort_id", 0)
                  if link.to_socket.is_multi_input else 0)
