"""Objects: data, creation, transforms, parenting, armature bones, pose and settings."""

import bpy

from .. import collect
from ..rna import custom_properties, dump
from . import data as data_exporter
from . import meshes
from .ids import object_collection_keys

OBJECT_SKIP = frozenset({
    "data", "parent", "parent_type", "parent_bone", "parent_vertices", "matrix_world",
    "matrix_local", "matrix_basis", "matrix_parent_inverse", "location", "rotation_euler",
    "rotation_quaternion", "rotation_axis_angle", "rotation_mode", "scale", "dimensions",
    "active_material", "mode", "field", "collision", "rigid_body", "rigid_body_constraint",
    "image_user", "motion_path", "animation_visualization", "pose", "shape_key",
    "lineart", "light_linking", "active_shape_key_index", "animation_data",
})
VISIBILITY_PROPS = frozenset({
    "hide_viewport", "hide_render", "hide_select", "visible_camera", "visible_diffuse",
    "visible_glossy", "visible_transmission", "visible_volume_scatter", "visible_shadow",
    "hide_probe_volume", "hide_probe_sphere", "hide_probe_plane",
})
BONE_SKIP = frozenset({
    "head", "tail", "head_local", "tail_local", "matrix", "matrix_local", "length", "parent",
    "children", "select", "select_head", "select_tail", "collections", "color",
    "bbone_custom_handle_start", "bbone_custom_handle_end", "head_radius_local",
})
BONE_COLLECTION_SKIP = frozenset({"bones", "children", "parent", "index", "child_number",
                                  "is_editable", "is_local_override", "is_visible_ancestors",
                                  "is_visible_effectively", "is_expanded", "is_solo"})
POSE_BONE_SKIP = frozenset({
    "location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale",
    "rotation_mode", "matrix", "matrix_basis", "matrix_channel", "head", "tail", "constraints",
    "bone", "parent", "child", "children", "custom_shape_transform", "color", "bone_group",
})
DATA_KINDS = {
    "MESH": "meshes", "CURVE": "curves", "FONT": "curves", "META": "metaballs",
    "LATTICE": "lattices", "LIGHT": "lights", "CAMERA": "cameras", "SPEAKER": "speakers",
    "LIGHT_PROBE": "lightprobes", "ARMATURE": "armatures",
}


def exported_as_mesh(ctx, obj):
    """True when the object's geometry is written as an evaluated mesh."""
    if obj.type in collect.CONVERTIBLE_TYPES:
        return ctx.options.convert_unsupported
    return obj.type == "MESH" and ctx.options.apply_modifiers and len(obj.modifiers) > 0


# ---- object data ------------------------------------------------------------------

def write_object_data(ctx):
    written = {}
    for obj in ctx.export.objects.values():
        data = obj.data
        if obj.type == "EMPTY":
            if data is not None:  # image empty
                ctx.object_data_keys[obj.as_pointer()] = ("images", ctx.key(data))
                if data.as_pointer() not in ctx.export.images:
                    ctx.export.images[data.as_pointer()] = data
            continue
        if exported_as_mesh(ctx, obj):
            key = "%s@%s" % (data.name if data is not None else obj.name, obj.name)
            try:
                mesh = meshes.evaluated_mesh(ctx, obj)
            except Exception as exc:
                ctx.report.warn("%s: could not convert to a mesh (%s), skipped" % (obj.name, exc))
                continue
            try:
                meshes.write_mesh(ctx, mesh, key, data.name if obj.type == "MESH" else obj.name)
            finally:
                bpy.data.meshes.remove(mesh)
            if obj.type != "MESH":
                ctx.report.warn("%s: %s object exported as a mesh" % (obj.name, obj.type.lower()))
            ctx.object_data_keys[obj.as_pointer()] = ("meshes", key)
            continue
        if obj.type in collect.CONVERTIBLE_TYPES:
            ctx.report.warn("%s: %s objects need 'Convert Unsupported' and were exported as empties"
                            % (obj.name, obj.type.lower()))
            continue
        kind = DATA_KINDS[obj.type]
        key = ctx.key(data)
        ctx.object_data_keys[obj.as_pointer()] = (kind, key)
        if data.as_pointer() in written:
            continue
        written[data.as_pointer()] = key
        _write_data(ctx, obj, data, key)


def _write_data(ctx, obj, data, key):
    if obj.type == "MESH":
        meshes.write_mesh(ctx, data, key)
    elif obj.type in ("CURVE", "FONT"):
        data_exporter.write_curve(ctx, data, key)
    elif obj.type == "META":
        data_exporter.write_metaball(ctx, data, key)
    elif obj.type == "LATTICE":
        data_exporter.write_lattice(ctx, data, key)
    elif obj.type == "LIGHT":
        data_exporter.write_light(ctx, data, key)
    elif obj.type == "CAMERA":
        data_exporter.write_camera(ctx, data, key)
    elif obj.type == "SPEAKER":
        data_exporter.write_simple(ctx, data, key, "speakers", "bpy.data.speakers.new(%r)" % data.name)
    elif obj.type == "LIGHT_PROBE":
        data_exporter.write_simple(ctx, data, key, "lightprobes",
                                   "bpy.data.lightprobes.new(%r, %r)" % (data.name, data.type))
    elif obj.type == "ARMATURE":
        data_exporter.write_armature(ctx, data, key)


# ---- creation ----------------------------------------------------------------------

def _is_parented(ctx, obj):
    return (ctx.options.parenting and obj.parent is not None
            and obj.parent.as_pointer() in ctx.export.objects)


def _transform_values(obj, parented):
    """Local transform when parented, otherwise the world transform."""
    if parented:
        location = tuple(obj.location)
        scale = tuple(obj.scale)
        mode = obj.rotation_mode
        if mode == "QUATERNION":
            rotation = tuple(obj.rotation_quaternion)
        elif mode == "AXIS_ANGLE":
            rotation = tuple(obj.rotation_axis_angle)
        else:
            rotation = tuple(obj.rotation_euler)
        return mode, location, rotation, scale
    location, quaternion, scale = obj.matrix_world.decompose()
    mode = obj.rotation_mode
    if mode == "QUATERNION":
        rotation = tuple(quaternion)
    elif mode == "AXIS_ANGLE":
        axis, angle = quaternion.to_axis_angle()
        rotation = (angle, axis.x, axis.y, axis.z)
    else:
        rotation = tuple(quaternion.to_euler(mode, obj.rotation_euler))
    return mode, tuple(location), rotation, tuple(scale)


def write_objects(ctx):
    w = ctx.w
    for obj in ctx.export.objects.values():
        w.begin_step("Object %s" % obj.name, "object_" + obj.name)
        data_key = ctx.object_data_keys.get(obj.as_pointer())
        data_code = "_ref(%r, %r)" % data_key if data_key else "None"
        w.line("O = _object(%r, %r, %s, %r)" % (ctx.key(obj), obj.name, data_code,
                                               object_collection_keys(ctx, obj)))
        parented = _is_parented(ctx, obj)
        if (obj.parent is not None and not parented and ctx.options.animation
                and obj.animation_data is not None and obj.animation_data.action is not None):
            ctx.report.warn("%s: animated, but its parent %s is not exported; keyframes stay in "
                            "parent space" % (obj.name, obj.parent.name))
        mode, location, rotation, scale = _transform_values(obj, parented)
        w.line("_transform(O, %r, %s, %s, %s)" % (mode, ctx.v(location), ctx.v(rotation), ctx.v(scale)))
        w.end_step()
        ctx.report.count("objects")


# ---- armatures -----------------------------------------------------------------------

def write_bones(ctx):
    for obj in ctx.export.objects.values():
        if obj.type != "ARMATURE" or not obj.data.bones:
            continue
        w = ctx.w
        armature = obj.data
        w.begin_step("Bones of %s" % obj.name, "bones_" + obj.name)
        w.line("O = _ref('objects', %r)" % ctx.key(obj))
        w.line("_bones(O, [")
        w.depth += 1
        for bone_collection in _bone_collections(armature):
            parent = bone_collection.parent.name if bone_collection.parent else None
            w.line("(%r, %r, %s)," % (bone_collection.name, parent,
                                      ctx.dict_code(dump(bone_collection, ctx, skip=BONE_COLLECTION_SKIP))))
        w.depth -= 1
        w.line("], [")
        w.depth += 1
        for bone in armature.bones:
            roll = bpy.types.Bone.AxisRollFromMatrix(bone.matrix_local.to_3x3())[1]
            props = dump(bone, ctx, skip=BONE_SKIP)
            if bone.parent is not None:
                props.insert(0, ("parent", ctx.v(bone.parent.name)))
                props.append(("use_connect", ctx.v(bone.use_connect)))  # edit-bone only
            names = [collection.name for collection in getattr(bone, "collections", ())]
            w.line("(%r, %s, %s, %s, %s, %r)," % (bone.name, ctx.v(tuple(bone.head_local)),
                                                  ctx.v(tuple(bone.tail_local)), ctx.v(roll),
                                                  ctx.dict_code(props, extra_depth=0), names))
        w.depth -= 1
        w.line("])")
        w.end_step()


def _bone_collections(armature):
    ordered = []

    def visit(collection):
        ordered.append(collection)
        for child in collection.children:
            visit(child)

    for root in getattr(armature, "collections", ()):
        visit(root)
    return ordered


def write_pose(ctx):
    for obj in ctx.export.objects.values():
        if obj.type != "ARMATURE" or obj.pose is None:
            continue
        w = ctx.w
        w.begin_step("Pose of %s" % obj.name, "pose_" + obj.name)
        w.line("O = _ref('objects', %r)" % ctx.key(obj))
        w.line("_pose(O, [")
        w.depth += 1
        for pose_bone in obj.pose.bones:
            mode = pose_bone.rotation_mode
            if mode == "QUATERNION":
                rotation = tuple(pose_bone.rotation_quaternion)
            elif mode == "AXIS_ANGLE":
                rotation = tuple(pose_bone.rotation_axis_angle)
            else:
                rotation = tuple(pose_bone.rotation_euler)
            custom = custom_properties(pose_bone, ctx) if ctx.options.custom_properties else []
            w.line("(%r, %r, %s, %s, %s, %s, %s)," % (
                pose_bone.name, mode, ctx.v(tuple(pose_bone.location)), ctx.v(rotation),
                ctx.v(tuple(pose_bone.scale)), ctx.dict_code(dump(pose_bone, ctx, skip=POSE_BONE_SKIP)),
                ctx.dict_code(custom)))
        w.depth -= 1
        w.line("])")
        w.end_step()


# ---- relations -----------------------------------------------------------------------

def write_parenting(ctx):
    parented = [obj for obj in ctx.export.objects.values() if _is_parented(ctx, obj)]
    if not parented:
        return
    w = ctx.w
    w.begin_step("Parenting", "parenting")
    for obj in parented:
        w.line("_parent(_ref('objects', %r), _ref('objects', %r), %r, %r, %s)" % (
            ctx.key(obj), ctx.key(obj.parent), obj.parent_type, obj.parent_bone,
            ctx.v(obj.matrix_parent_inverse)))
        if obj.parent_type in ("VERTEX", "VERTEX_3"):
            w.line("_parent_vertices(_ref('objects', %r), %s)" % (ctx.key(obj), ctx.v(tuple(obj.parent_vertices))))
    w.end_step()


def write_deferred(ctx):
    """Data-level properties that point at objects (bevel objects, DOF focus...)."""
    if not ctx.deferred:
        return
    w = ctx.w
    w.begin_step("Object references in object data", "data_object_refs")
    for owner, entries in ctx.deferred:
        target = "_ref(%r, %r)" % owner[:2]
        if len(owner) > 2:
            target += "." + owner[2]
        w.line("_props(%s, %s)" % (target, ctx.dict_code(entries)))
    w.end_step()


def write_mesh_object_data(ctx):
    """Vertex groups and shape keys, which live on objects or need one."""
    options = ctx.options
    meshes_done = set()  # vertex group names and shape keys live on the mesh
    for obj in ctx.export.objects.values():
        if obj.type != "MESH":
            continue
        mesh = obj.data
        evaluated = exported_as_mesh(ctx, obj)
        shared = mesh.as_pointer() in meshes_done and not evaluated
        want_groups = options.vertex_groups and len(obj.vertex_groups) > 0 and not shared
        want_keys = options.shape_keys and not evaluated and mesh.shape_keys is not None and not shared
        if not evaluated:
            meshes_done.add(mesh.as_pointer())
        if not (want_groups or want_keys):
            continue
        w = ctx.w
        w.begin_step("Vertex groups and shape keys of %s" % obj.name, "mesh_extras_" + obj.name)
        w.line("O = _ref('objects', %r)" % ctx.key(obj))
        if want_groups:
            source = meshes.evaluated_mesh(ctx, obj) if evaluated else mesh
            try:
                meshes.write_vertex_groups(ctx, obj, source)
            finally:
                if evaluated:
                    bpy.data.meshes.remove(source)
        if want_keys:
            meshes.write_shape_keys(ctx, obj, mesh)
        w.end_step()
    if options.apply_modifiers:
        for obj in ctx.export.objects.values():
            if obj.type == "MESH" and obj.modifiers and obj.data.shape_keys is not None:
                ctx.report.warn("%s: shape keys are dropped when modifiers are applied" % obj.name)


# ---- settings -------------------------------------------------------------------------

def write_object_settings(ctx):
    w = ctx.w
    options = ctx.options
    skip = set(OBJECT_SKIP)
    if not options.visibility:
        skip |= VISIBILITY_PROPS
    for obj in ctx.export.objects.values():
        w.begin_step("Settings of %s" % obj.name, "settings_" + obj.name)
        w.line("O = _ref('objects', %r)" % ctx.key(obj))
        w.line("_props(O, %s)" % ctx.dict_code(dump(obj, ctx, skip=skip)))
        if options.custom_properties:
            custom = custom_properties(obj, ctx)
            if custom:
                w.line("_idprops(O, %s)" % ctx.dict_code(custom))
        if options.materials and obj.material_slots:
            slots = [(slot.link, ctx.key(slot.material) if slot.material is not None else None)
                     for slot in obj.material_slots]
            if any(link == "OBJECT" for link, _ in slots):
                w.line("_obj_mats(O, %r)" % slots)
            w.line("_set(O, 'active_material_index', %d)" % obj.active_material_index)
        if options.visibility and obj.hide_get():
            w.line("O.hide_set(True)")
        if obj == ctx.scene.camera:
            w.line("if bpy.context.scene.camera is None:  # never replace an existing camera")
            w.line("    bpy.context.scene.camera = O")
        w.end_step()
