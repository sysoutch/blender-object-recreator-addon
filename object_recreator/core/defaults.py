"""Fresh "baseline" instances used to leave default values out of scripts.

A setting only has to be written when it differs from what the generated
script gets anyway when it creates the datablock, modifier, node or constraint.
RNA defaults are not reliable for that (node init functions, sockets and many
datablocks start with other values), so each baseline is a real, freshly made
instance created the same way the runtime creates it. Every temporary
datablock is removed again in :meth:`Baselines.close`.

When no baseline can be made for a struct, ``None`` is returned and every
setting is written, so the result is never less complete than without this.
"""

import bpy

# Prefix of every temporary datablock (never kept in the file).
TEMP_NAME = "~objrec_baseline"

# Object type -> function creating fresh object data of that type.
_OBJECT_DATA = {
    "MESH": lambda: bpy.data.meshes.new(TEMP_NAME),
    "CURVE": lambda: bpy.data.curves.new(TEMP_NAME, "CURVE"),
    "SURFACE": lambda: bpy.data.curves.new(TEMP_NAME, "SURFACE"),
    "FONT": lambda: bpy.data.curves.new(TEMP_NAME, "FONT"),
    "META": lambda: bpy.data.metaballs.new(TEMP_NAME),
    "LATTICE": lambda: bpy.data.lattices.new(TEMP_NAME),
    "ARMATURE": lambda: bpy.data.armatures.new(TEMP_NAME),
    "CAMERA": lambda: bpy.data.cameras.new(TEMP_NAME),
    "SPEAKER": lambda: bpy.data.speakers.new(TEMP_NAME),
    "EMPTY": lambda: None,
}

# Curve subclass identifier -> curve type for ``bpy.data.curves.new``.
_CURVE_TYPES = {"Curve": "CURVE", "SurfaceCurve": "SURFACE", "TextCurve": "FONT"}


class Baselines:
    """Lazily created baseline instances, cached per struct type."""

    def __init__(self):
        self._cache = {}
        self._temp_ids = []

    # ---- public -----------------------------------------------------------------

    def find(self, struct):
        """Return a fresh instance comparable to ``struct``, or ``None``."""
        try:
            key, factory = self._factory(struct)
        except Exception:
            return None
        if key is None:
            return None
        if key not in self._cache:
            try:
                self._cache[key] = factory()
            except Exception:
                self._cache[key] = None
        return self._cache[key]

    def close(self):
        """Remove every temporary datablock."""
        self._cache.clear()
        ids = [idb for idb in self._temp_ids if _alive(idb)]
        self._temp_ids.clear()
        # Objects first: they use the other temporary datablocks.
        for idb in sorted(ids, key=lambda idb: not isinstance(idb, bpy.types.Object)):
            if not _alive(idb):
                continue
            try:
                _collection_of(idb).remove(idb, do_unlink=True)
            except Exception:
                pass

    # ---- helpers --------------------------------------------------------------------

    def _keep(self, idb):
        if idb is not None:
            self._temp_ids.append(idb)
        return idb

    def _object(self, obj_type):
        key = ("object", obj_type)
        if key not in self._cache:
            make_data = _OBJECT_DATA.get(obj_type)
            obj = None
            if make_data is not None:
                try:
                    data = self._keep(make_data())
                    obj = self._keep(bpy.data.objects.new(TEMP_NAME, data))
                except Exception:
                    obj = None
            self._cache[key] = obj
        return self._cache[key]

    def _tree(self, tree_type):
        key = ("tree", tree_type)
        if key not in self._cache:
            try:
                self._cache[key] = self._keep(bpy.data.node_groups.new(TEMP_NAME, tree_type))
            except Exception:
                self._cache[key] = None
        return self._cache[key]

    def _id(self, make):
        return lambda: self._keep(make())

    def _temp(self, name, make):
        """A cached temporary datablock that baselines of nested structs live on."""
        key = ("temp", name)
        if key not in self._cache:
            try:
                self._cache[key] = self._keep(make())
            except Exception:
                self._cache[key] = None
        return self._cache[key]

    def _factory(self, struct):
        """Return ``(cache key, factory)`` for ``struct``; key ``None`` if unknown."""
        identifier = struct.bl_rna.identifier
        new = None

        if isinstance(struct, bpy.types.Object):
            return ("object", struct.type), lambda: self._object(struct.type)
        if isinstance(struct, bpy.types.Mesh):
            new = lambda: bpy.data.meshes.new(TEMP_NAME)
        elif isinstance(struct, bpy.types.Material):
            new = lambda: bpy.data.materials.new(TEMP_NAME)
        elif isinstance(struct, bpy.types.World):
            new = lambda: bpy.data.worlds.new(TEMP_NAME)
        elif isinstance(struct, bpy.types.Light):
            light_type = struct.type
            new = lambda: bpy.data.lights.new(TEMP_NAME, light_type)
            return (identifier, light_type), self._id(new)
        elif isinstance(struct, bpy.types.Camera):
            new = lambda: bpy.data.cameras.new(TEMP_NAME)
        elif isinstance(struct, bpy.types.Curve):
            curve_type = _CURVE_TYPES.get(identifier)
            if curve_type is None:
                return None, None
            new = lambda: bpy.data.curves.new(TEMP_NAME, curve_type)
        elif isinstance(struct, bpy.types.MetaBall):
            new = lambda: bpy.data.metaballs.new(TEMP_NAME)
        elif isinstance(struct, bpy.types.Lattice):
            new = lambda: bpy.data.lattices.new(TEMP_NAME)
        elif isinstance(struct, bpy.types.Armature):
            new = lambda: bpy.data.armatures.new(TEMP_NAME)
        elif isinstance(struct, bpy.types.Speaker):
            new = lambda: bpy.data.speakers.new(TEMP_NAME)
        elif isinstance(struct, bpy.types.LightProbe):
            probe_type = struct.type
            new = lambda: bpy.data.lightprobes.new(TEMP_NAME, probe_type)
            return (identifier, probe_type), self._id(new)
        elif isinstance(struct, bpy.types.Collection):
            new = lambda: bpy.data.collections.new(TEMP_NAME)
        elif isinstance(struct, bpy.types.Texture):
            texture_type = struct.type
            new = lambda: bpy.data.textures.new(TEMP_NAME, texture_type)
            return (identifier, texture_type), self._id(new)
        elif isinstance(struct, bpy.types.NodeTree):
            tree_type = struct.bl_idname
            return ("tree", tree_type), lambda: self._tree(tree_type)
        if new is not None:
            return identifier, self._id(new)

        if isinstance(struct, bpy.types.Node):
            tree_type = struct.id_data.bl_idname
            bl_idname = struct.bl_idname

            def make_node():
                tree = self._tree(tree_type)
                return tree.nodes.new(bl_idname) if tree is not None else None
            return ("node", tree_type, bl_idname), make_node
        if isinstance(struct, bpy.types.Modifier):
            owner_type = struct.id_data.type
            modifier_type = struct.type

            def make_modifier():
                obj = self._object(owner_type)
                return obj.modifiers.new(TEMP_NAME, modifier_type) if obj is not None else None
            return ("modifier", owner_type, modifier_type), make_modifier
        if isinstance(struct, bpy.types.Constraint):
            constraint_type = struct.type

            def make_constraint():
                obj = self._object("EMPTY")
                return obj.constraints.new(constraint_type) if obj is not None else None
            return ("constraint", constraint_type), make_constraint
        if isinstance(struct, bpy.types.Spline):
            spline_type = struct.type

            def make_spline():
                curve = self._temp("curve", lambda: bpy.data.curves.new(TEMP_NAME, "CURVE"))
                return curve.splines.new(spline_type) if curve is not None else None
            return ("spline", spline_type), make_spline
        if isinstance(struct, bpy.types.MetaElement):
            element_type = struct.type

            def make_element():
                meta = self._temp("metaball", lambda: bpy.data.metaballs.new(TEMP_NAME))
                return meta.elements.new(type=element_type) if meta is not None else None
            return ("meta_element", element_type), make_element
        if isinstance(struct, bpy.types.NodeTreeInterfaceSocket):
            tree_type = struct.id_data.bl_idname
            in_out = struct.in_out
            socket_type = struct.socket_type

            def make_socket():
                tree = self._tree(tree_type)
                return tree.interface.new_socket(TEMP_NAME, in_out=in_out, socket_type=socket_type)
            return ("interface_socket", tree_type, in_out, socket_type), make_socket
        if isinstance(struct, bpy.types.NodeTreeInterfacePanel):
            tree_type = struct.id_data.bl_idname

            def make_panel():
                return self._tree(tree_type).interface.new_panel(TEMP_NAME)
            return ("interface_panel", tree_type), make_panel
        nested = _NESTED.get(identifier)
        if nested is not None:
            owner_name, make_owner, attribute = nested

            def make_nested():
                owner = self._temp(owner_name, make_owner)
                value = getattr(owner, attribute)
                return value[0] if attribute == "text_boxes" else value
            return ("nested", identifier), make_nested
        return None, None


# Nested structs: identifier -> (temp owner name, owner factory, attribute).
_NESTED = {
    "CameraDOFSettings": ("camera", lambda: bpy.data.cameras.new(TEMP_NAME), "dof"),
    "TextBox": ("text", lambda: bpy.data.curves.new(TEMP_NAME, "FONT"), "text_boxes"),
    "WorldLighting": ("world", lambda: bpy.data.worlds.new(TEMP_NAME), "light_settings"),
    "WorldMistSettings": ("world", lambda: bpy.data.worlds.new(TEMP_NAME), "mist_settings"),
}


def _alive(idb):
    try:
        idb.name
        return True
    except ReferenceError:
        return False


def _collection_of(idb):
    for cls, attr in ((bpy.types.Object, "objects"), (bpy.types.Mesh, "meshes"),
                      (bpy.types.Curve, "curves"), (bpy.types.MetaBall, "metaballs"),
                      (bpy.types.Lattice, "lattices"), (bpy.types.Armature, "armatures"),
                      (bpy.types.Camera, "cameras"), (bpy.types.Speaker, "speakers"),
                      (bpy.types.Light, "lights"), (bpy.types.LightProbe, "lightprobes"),
                      (bpy.types.Material, "materials"), (bpy.types.World, "worlds"),
                      (bpy.types.Collection, "collections"), (bpy.types.Texture, "textures"),
                      (bpy.types.NodeTree, "node_groups")):
        if isinstance(idb, cls):
            return getattr(bpy.data, attr)
    raise TypeError(idb)
