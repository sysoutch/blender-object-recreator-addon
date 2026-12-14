"""Generic reading of Blender (RNA) properties.

Instead of hard-coding every modifier, constraint, node or light setting, the
generator walks the RNA description of a struct and writes every writable
property. That keeps the add-on complete for new Blender versions and for
settings added by other add-ons.
"""

import bpy

from .pyfmt import Literal

# Properties never written by the generic dump: identity, internal state, or
# handled explicitly by an exporter.
SKIP_COMMON = frozenset({
    "rna_type", "name", "name_full", "bl_idname", "bl_label", "bl_description",
    "bl_icon", "bl_static_type", "bl_width_default", "bl_width_min", "bl_width_max",
    "bl_height_default", "bl_height_min", "bl_height_max", "use_fake_user",
    "use_extra_user", "tag", "is_runtime_data", "is_evaluated", "asset_data",
    "override_library", "library_weak_reference", "session_uid",
    "is_embedded_data", "is_missing", "is_library_indirect", "id_type",
    "is_editmode", "users", "original", "library", "preview",
    # selection state is not part of the scene's content
    "select", "select_head", "select_tail",
})

_ID_KINDS = []


def _id_kinds():
    """(ID subclass, bpy.data collection name) pairs, most specific first."""
    if not _ID_KINDS:
        for prop in bpy.types.BlendData.bl_rna.properties:
            if prop.type != "COLLECTION" or prop.fixed_type is None:
                continue
            cls = getattr(bpy.types, prop.fixed_type.identifier, None)
            if isinstance(cls, type) and issubclass(cls, bpy.types.ID) and cls is not bpy.types.ID:
                _ID_KINDS.append((cls, prop.identifier))
    return _ID_KINDS


def id_kind(idb):
    """Name of the ``bpy.data`` collection ``idb`` lives in, e.g. ``"objects"``."""
    for cls, kind in _id_kinds():
        if isinstance(idb, cls):
            return kind
    return None


def _locked(struct, identifier):
    """True when a property is read-only in the struct's current state
    (for example texture space while auto texture space is on)."""
    try:
        return struct.is_property_readonly(identifier)
    except Exception:
        return False


def _is_set(struct, identifier):
    try:
        return struct.is_property_set(identifier)
    except Exception:
        return True


def iter_props(struct, skip=()):
    """Yield the RNA properties of ``struct`` that a generic dump considers."""
    for prop in struct.bl_rna.properties:
        identifier = prop.identifier
        if identifier in SKIP_COMMON or identifier in skip:
            continue
        yield prop


def dump(struct, ctx, skip=()):
    """Return ``[(identifier, code)]`` for every writable property of ``struct``.

    ID pointers are written as ``_ref(kind, key)`` so they resolve to the
    recreated datablock at run time. Nested structs and collections are left
    to the specific exporters.
    """
    entries = []
    for prop in iter_props(struct, skip):
        identifier = prop.identifier
        if prop.type == "COLLECTION":
            continue
        if prop.is_runtime and not _is_set(struct, identifier):
            # Defined by another add-on and never changed: nothing to keep.
            continue
        try:
            value = getattr(struct, identifier)
        except Exception:
            continue
        if prop.type == "POINTER":
            if prop.is_readonly or value is None or _locked(struct, identifier):
                continue
            if isinstance(value, bpy.types.ID):
                code = ctx.ref(value)
                if code:
                    entries.append((identifier, code))
            continue
        if prop.is_readonly or _locked(struct, identifier):
            continue
        if prop.type == "ENUM" and prop.is_enum_flag:
            value = set(value)
        try:
            entries.append((identifier, ctx.fmt.value(value)))
        except TypeError:
            continue
    return entries


def iter_ids(struct):
    """Yield ID datablocks referenced by writable pointer properties."""
    for prop in struct.bl_rna.properties:
        if prop.type != "POINTER" or prop.identifier in SKIP_COMMON:
            continue
        try:
            value = getattr(struct, prop.identifier)
        except Exception:
            continue
        if isinstance(value, bpy.types.ID) and not prop.is_readonly:
            yield value
    yield from iter_idprop_ids(struct)


def iter_idprop_ids(owner):
    """Yield IDs stored in custom (ID) properties, e.g. geometry nodes inputs."""
    try:
        keys = list(owner.keys())
    except Exception:
        return
    for key in keys:
        try:
            value = owner[key]
        except Exception:
            continue
        if isinstance(value, bpy.types.ID):
            yield value


def custom_properties(owner, ctx):
    """``[(key, code)]`` for user custom properties of ``owner``."""
    entries = []
    try:
        keys = list(owner.keys())
    except Exception:
        return entries
    registered = set()
    for prop in owner.bl_rna.properties:
        registered.add(prop.identifier)
    for key in keys:
        if key.startswith("_RNA_UI") or key in registered:
            continue
        try:
            value = owner[key]
        except Exception:
            continue
        if isinstance(value, bpy.types.ID):
            code = ctx.ref(value)
        else:
            try:
                code = ctx.fmt.value(value)
            except TypeError:
                continue
        entries.append((key, code))
    return entries


def literal(code):
    return Literal(code)
