"""Modifiers (including geometry nodes inputs) and constraints."""

import bpy

from ..rna import dump

MODIFIER_SKIP = frozenset({"type", "is_override_data", "persistent_uid", "execution_time",
                           "is_active", "is_pin_to_last"})
CONSTRAINT_SKIP = frozenset({"type", "is_valid", "is_override_data", "active", "error_location",
                             "error_rotation"})
TARGET_SKIP = frozenset()
# Modifiers whose settings or bound data cannot be rebuilt from a script.
PHYSICS_MODIFIERS = frozenset({"CLOTH", "SOFT_BODY", "FLUID", "DYNAMIC_PAINT", "COLLISION",
                               "PARTICLE_SYSTEM", "SURFACE"})
BIND_MODIFIERS = frozenset({"SURFACE_DEFORM", "MESH_DEFORM", "LAPLACIANDEFORM", "CORRECTIVE_SMOOTH"})


def write_modifiers(ctx):
    if not ctx.options.modifiers:
        return
    from .objects import exported_as_mesh
    for obj in ctx.export.objects.values():
        if not obj.modifiers or exported_as_mesh(ctx, obj):
            continue
        w = ctx.w
        w.begin_step("Modifiers of %s" % obj.name, "modifiers_" + obj.name)
        w.line("O = _ref('objects', %r)" % ctx.key(obj))
        for modifier in obj.modifiers:
            _write_modifier(ctx, obj, modifier)
        w.end_step()
        ctx.report.count("modifiers", len(obj.modifiers))


def _write_modifier(ctx, obj, modifier):
    w = ctx.w
    if modifier.type in PHYSICS_MODIFIERS:
        ctx.report.warn("%s: %s modifier %r is recreated without its simulation settings"
                        % (obj.name, modifier.type.lower(), modifier.name))
        if modifier.type in ("PARTICLE_SYSTEM", "SURFACE"):
            return
    if modifier.type in BIND_MODIFIERS and getattr(modifier, "is_bound", False):
        ctx.report.warn("%s: modifier %r has to be bound again" % (obj.name, modifier.name))
    if modifier.type == "MULTIRES":
        ctx.report.warn("%s: multires sculpt levels are not exported" % obj.name)
    w.line("md = _modifier(O, %r, %r, %s)" % (modifier.name, modifier.type,
                                              ctx.dict_code(dump(modifier, ctx, skip=MODIFIER_SKIP))))
    if modifier.type == "NODES" and modifier.node_group is not None:
        _write_node_inputs(ctx, modifier)
    if modifier.type == "HOOK":
        indices = tuple(modifier.vertex_indices)
        if indices:
            w.line("_hook_vertices(md, %s)" % ctx.v(indices))


def _idprop_code(ctx, value):
    if value is None:
        return "None"
    if isinstance(value, bpy.types.ID):
        return ctx.ref(value) or "None"
    try:
        return ctx.v(value)
    except TypeError:
        return "None"


def _write_node_inputs(ctx, modifier):
    """Geometry nodes inputs keyed by socket position (identifiers change)."""
    inputs, outputs = [], []
    position = {"INPUT": 0, "OUTPUT": 0}
    for item in modifier.node_group.interface.items_tree:
        if item.item_type != "SOCKET":
            continue
        index = position[item.in_out]
        position[item.in_out] += 1
        identifier = item.identifier
        if item.in_out == "INPUT":
            value = modifier.get(identifier)
            use_attribute = modifier.get(identifier + "_use_attribute")
            attribute_name = modifier.get(identifier + "_attribute_name")
            if value is None and use_attribute is None and attribute_name is None:
                continue
            inputs.append("(%d, %s, %s, %s)" % (index, _idprop_code(ctx, value),
                                                _idprop_code(ctx, use_attribute),
                                                _idprop_code(ctx, attribute_name)))
        else:
            attribute_name = modifier.get(identifier + "_attribute_name")
            if attribute_name:
                outputs.append("(%d, %r)" % (index, attribute_name))
    ctx.w.line("_gn_inputs(md, [%s], [%s])" % (", ".join(inputs), ", ".join(outputs)))


def write_constraints(ctx):
    if not ctx.options.constraints:
        return
    for obj in ctx.export.objects.values():
        bone_constraints = []
        if obj.pose is not None:
            bone_constraints = [pose_bone for pose_bone in obj.pose.bones if pose_bone.constraints]
        if not obj.constraints and not bone_constraints:
            continue
        w = ctx.w
        w.begin_step("Constraints of %s" % obj.name, "constraints_" + obj.name)
        w.line("O = _ref('objects', %r)" % ctx.key(obj))
        for constraint in obj.constraints:
            _write_constraint(ctx, "O", constraint)
        for pose_bone in bone_constraints:
            for constraint in pose_bone.constraints:
                _write_constraint(ctx, "O.pose.bones[%r]" % pose_bone.name, constraint)
        w.end_step()


def _write_constraint(ctx, owner, constraint):
    targets = [ctx.dict_code(dump(target, ctx, skip=TARGET_SKIP))
               for target in getattr(constraint, "targets", ())]
    ctx.w.line("_constraint(%s, %r, %r, %s, [%s])" % (
        owner, constraint.name, constraint.type,
        ctx.dict_code(dump(constraint, ctx, skip=CONSTRAINT_SKIP)), ", ".join(targets)))
    ctx.report.count("constraints")
