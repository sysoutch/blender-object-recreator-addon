"""Object data other than meshes: curves, text, metaballs, lattices, lights,
cameras, speakers, light probes and armatures."""

from ..rna import dump
from .meshes import read_array

# Object pointers can only be resolved once every object exists, so data-level
# references such as a curve's bevel object are written in a later step.
OBJECT_REF_PREFIX = "_ref('objects'"

CURVE_SKIP = frozenset({"splines", "materials", "shape_keys", "animation_data", "cycles",
                        "body_format", "text_boxes", "edit_format", "texspace_location",
                        "texspace_size"})
SPLINE_SKIP = frozenset({"type", "points", "bezier_points", "point_count_u", "point_count_v"})
TEXT_FORMAT_PROPS = ("use_bold", "use_italic", "use_underline", "use_small_caps", "material_index", "kerning")
META_SKIP = frozenset({"elements", "materials", "animation_data", "cycles"})
ELEMENT_SKIP = frozenset({"type", "select"})
LATTICE_DIMENSIONS = ("points_u", "points_v", "points_w")
LATTICE_SKIP = frozenset({"points", "animation_data", "shape_keys"}) | frozenset(LATTICE_DIMENSIONS)
LIGHT_SKIP = frozenset({"type", "node_tree", "use_nodes", "animation_data", "cycles"})
CAMERA_SKIP = frozenset({"dof", "background_images", "animation_data", "cycles", "stereo"})
SIMPLE_SKIP = frozenset({"animation_data", "type"})
ARMATURE_SKIP = frozenset({"bones", "edit_bones", "collections", "collections_all", "animation_data"})


def split_object_refs(entries):
    immediate, deferred = [], []
    for entry in entries:
        (deferred if OBJECT_REF_PREFIX in entry[1] else immediate).append(entry)
    return immediate, deferred


def _props_line(ctx, entries, owner_key):
    """Write ``_props(data, ...)``; object references are deferred."""
    immediate, deferred = split_object_refs(entries)
    ctx.w.line("_props(data, %s)" % ctx.dict_code(immediate))
    if deferred:
        ctx.deferred.append((owner_key, deferred))


def _materials_line(ctx, data):
    if not ctx.options.materials or not data.materials:
        return
    keys = [ctx.key(material) if material is not None else None for material in data.materials]
    ctx.w.line("_mats(data, %r)" % keys)


# ---- curves and text -------------------------------------------------------------

def write_curve(ctx, curve, key):
    w = ctx.w
    is_text = curve.bl_rna.identifier == "TextCurve"
    w.begin_step(("Text %s" if is_text else "Curve %s") % curve.name, "curve_" + curve.name)
    w.line("data = _reg('curves', %r, bpy.data.curves.new(%r, %r))" % (key, curve.name, "FONT" if is_text else "CURVE"))
    _props_line(ctx, dump(curve, ctx, skip=CURVE_SKIP), ("curves", key))
    w.line("_props(data, %s)" % ctx.dict_code([
        (name, ctx.v(getattr(curve, name))) for name in ("texspace_location", "texspace_size")
        if hasattr(curve, name) and not getattr(curve, "use_auto_texspace", True)]))
    if is_text:
        _write_text_details(ctx, curve)
    else:
        for spline in curve.splines:
            _write_spline(ctx, spline)
    _materials_line(ctx, curve)
    w.end_step()
    ctx.report.count("curves")


def _write_spline(ctx, spline):
    points = []
    if spline.type == "BEZIER":
        elements = spline.bezier_points
        count = len(elements)
        for attr in ("co", "handle_left", "handle_right"):
            points.append((attr, ctx.array(read_array(elements, attr, count * 3, "f"), "f")))
        for attr in ("radius", "tilt", "weight_softbody"):
            points.append((attr, ctx.array(read_array(elements, attr, count, "f"), "f")))
        points.append(("handle_left_type", ctx.v([point.handle_left_type for point in elements])))
        points.append(("handle_right_type", ctx.v([point.handle_right_type for point in elements])))
    else:
        elements = spline.points
        count = len(elements)
        points.append(("co", ctx.array(read_array(elements, "co", count * 4, "f"), "f")))
        for attr in ("radius", "tilt", "weight_softbody"):
            points.append((attr, ctx.array(read_array(elements, attr, count, "f"), "f")))
    ctx.w.line("_spline(data, %r, %s, %s)" % (
        spline.type, ctx.dict_code(dump(spline, ctx, skip=SPLINE_SKIP)), ctx.dict_code(points)))


def _write_text_details(ctx, curve):
    w = ctx.w
    formats = []
    for index, character in enumerate(curve.body_format):
        values = [(name, ctx.v(getattr(character, name))) for name in TEXT_FORMAT_PROPS
                  if hasattr(character, name) and getattr(character, name)]
        if values:
            formats.append("(%d, %s)" % (index, ctx.dict_code(values)))
    if formats:
        w.line("_text_formats(data, [%s])" % ", ".join(formats))
    if len(curve.text_boxes) > 1:
        ctx.report.warn("text %s: only the first text box is exported" % curve.name)
    if curve.text_boxes:
        w.line("_props(data.text_boxes[0], %s)" % ctx.dict_code(dump(curve.text_boxes[0], ctx)))


# ---- other data ---------------------------------------------------------------------

def write_metaball(ctx, meta, key):
    w = ctx.w
    w.begin_step("Metaball %s" % meta.name, "metaball_" + meta.name)
    w.line("data = _reg('metaballs', %r, bpy.data.metaballs.new(%r))" % (key, meta.name))
    w.line("_props(data, %s)" % ctx.dict_code(dump(meta, ctx, skip=META_SKIP)))
    elements = ["(%r, %s)" % (element.type, ctx.dict_code(dump(element, ctx, skip=ELEMENT_SKIP)))
                for element in meta.elements]
    w.line("_meta_elements(data, [%s])" % ", ".join(elements))
    _materials_line(ctx, meta)
    w.end_step()


def write_lattice(ctx, lattice, key):
    w = ctx.w
    w.begin_step("Lattice %s" % lattice.name, "lattice_" + lattice.name)
    w.line("data = _reg('lattices', %r, bpy.data.lattices.new(%r))" % (key, lattice.name))
    w.line("_props(data, %s)" % ctx.dict_code([(name, ctx.v(getattr(lattice, name))) for name in LATTICE_DIMENSIONS]))
    w.line("_props(data, %s)" % ctx.dict_code(dump(lattice, ctx, skip=LATTICE_SKIP)))
    count = len(lattice.points)
    positions = read_array(lattice.points, "co_deform", count * 3, "f")
    weights = read_array(lattice.points, "weight_softbody", count, "f")
    w.line("_lattice_points(data, %s, %s)" % (ctx.array(positions, "f"), ctx.array(weights, "f")))
    w.end_step()


def write_light(ctx, light, key):
    w = ctx.w
    w.begin_step("Light %s" % light.name, "light_" + light.name)
    w.line("data = _reg('lights', %r, bpy.data.lights.new(%r, %r))" % (key, light.name, light.type))
    w.line("_props(data, %s)" % ctx.dict_code(dump(light, ctx, skip=LIGHT_SKIP)))
    tree = getattr(light, "node_tree", None)
    if getattr(light, "use_nodes", False) and tree is not None and (len(tree.nodes) > 2 or len(tree.links) > 1):
        ctx.report.warn("light %s: light node trees are not exported" % light.name)
    w.end_step()


def write_camera(ctx, camera, key):
    w = ctx.w
    w.begin_step("Camera %s" % camera.name, "camera_" + camera.name)
    w.line("data = _reg('cameras', %r, bpy.data.cameras.new(%r))" % (key, camera.name))
    w.line("_props(data, %s)" % ctx.dict_code(dump(camera, ctx, skip=CAMERA_SKIP)))
    immediate, deferred = split_object_refs(dump(camera.dof, ctx))
    w.line("_props(data.dof, %s)" % ctx.dict_code(immediate))
    if deferred:
        ctx.deferred.append((("cameras", key, "dof"), deferred))
    w.end_step()


def write_simple(ctx, data, key, kind, constructor):
    """Speakers and light probes: constructor plus a generic property dump."""
    w = ctx.w
    w.begin_step("%s %s" % (kind.rstrip("s").title(), data.name), kind + "_" + data.name)
    w.line("data = _reg(%r, %r, %s)" % (kind, key, constructor))
    w.line("_props(data, %s)" % ctx.dict_code(dump(data, ctx, skip=SIMPLE_SKIP)))
    w.end_step()


def write_armature(ctx, armature, key):
    w = ctx.w
    w.begin_step("Armature %s" % armature.name, "armature_" + armature.name)
    w.line("data = _reg('armatures', %r, bpy.data.armatures.new(%r))" % (key, armature.name))
    w.line("_props(data, %s)" % ctx.dict_code(dump(armature, ctx, skip=ARMATURE_SKIP)))
    w.end_step()
    ctx.report.count("armatures")
