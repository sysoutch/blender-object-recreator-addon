"""Keyframe animation of objects, their data and shape keys."""

from ..rna import dump
from .meshes import read_array

FCURVE_SKIP = frozenset({
    "data_path", "array_index", "group", "keyframe_points", "modifiers", "sampled_points",
    "driver", "is_valid", "is_empty", "select", "color",
})
ACTION_PROPS = ("use_frame_range", "frame_start", "frame_end", "use_cyclic")
KEY_ENUMS = ("interpolation", "handle_left_type", "handle_right_type", "easing")
DATA_KINDS = {"lights": "lights", "cameras": "cameras"}


def _fcurves(animation_data):
    """F-curves of the assigned action, for slotted (4.4+) and legacy actions."""
    action = animation_data.action
    slot = getattr(animation_data, "action_slot", None)
    if slot is not None:
        try:
            from bpy_extras import anim_utils
            channelbag = anim_utils.action_get_channelbag_for_slot(action, slot)
            if channelbag is not None:
                return list(channelbag.fcurves)
        except (ImportError, AttributeError):
            pass
    return list(getattr(action, "fcurves", ()))


def write_animation(ctx):
    if not ctx.options.animation:
        return
    for obj in ctx.export.objects.values():
        targets = [("_ref('objects', %r)" % ctx.key(obj), obj)]
        data_key = ctx.object_data_keys.get(obj.as_pointer())
        if data_key is not None and obj.data is not None and data_key[0] != "images":
            targets.append(("_ref(%r, %r)" % data_key, obj.data))
        if obj.type == "MESH" and obj.data.shape_keys is not None and ctx.options.shape_keys:
            targets.append(("_ref('objects', %r).data.shape_keys" % ctx.key(obj), obj.data.shape_keys))
        for owner_code, idb in targets:
            _write_owner(ctx, obj, owner_code, idb)


def _write_owner(ctx, obj, owner_code, idb):
    animation_data = getattr(idb, "animation_data", None)
    if animation_data is None:
        return
    if animation_data.drivers:
        ctx.report.warn("%s: drivers are not exported" % idb.name)
    if animation_data.nla_tracks:
        ctx.report.warn("%s: NLA tracks are not exported" % idb.name)
    action = animation_data.action
    if action is None:
        return
    fcurves = _fcurves(animation_data)
    if not fcurves:
        return
    w = ctx.w
    w.begin_step("Animation of %s" % idb.name, "animation_" + idb.name)
    w.line("owner = %s" % owner_code)
    action_props = [(name, ctx.v(getattr(action, name))) for name in ACTION_PROPS if hasattr(action, name)]
    w.line("_anim(owner, %r, %s, [" % (action.name, ctx.dict_code(action_props)))
    w.depth += 1
    for fcurve in fcurves:
        points = fcurve.keyframe_points
        count = len(points)
        keys = [(attr, ctx.array(read_array(points, attr, count * 2, "f"), "f"))
                for attr in ("co", "handle_left", "handle_right")]
        for attr in KEY_ENUMS:
            values = [getattr(point, attr) for point in points]
            if not values:
                continue
            keys.append((attr, ctx.v(values[0] if len(set(values)) == 1 else values)))
        group = fcurve.group.name if fcurve.group is not None else ""
        w.line("(%r, %d, %r, %s, %s)," % (fcurve.data_path, fcurve.array_index, group,
                                          ctx.dict_code(dump(fcurve, ctx, skip=FCURVE_SKIP)),
                                          ctx.dict_code(keys)))
    w.depth -= 1
    w.line("])")
    w.end_step()
    ctx.report.count("actions")
