"""Decide what goes into the script: the chosen objects plus their dependencies."""

import bpy

from . import options as opt
from .rna import iter_ids

# Object types the add-on rebuilds natively.
NATIVE_TYPES = frozenset({
    "MESH", "CURVE", "FONT", "EMPTY", "LIGHT", "CAMERA", "ARMATURE",
    "META", "LATTICE", "SPEAKER", "LIGHT_PROBE",
})
# Object types that can be written as a mesh (evaluated geometry) instead.
CONVERTIBLE_TYPES = frozenset({"SURFACE", "CURVES", "POINTCLOUD"})


class ExportSet:
    """Ordered sets of datablocks to write, keyed by pointer."""

    def __init__(self, context, options, report):
        self.context = context
        self.options = options
        self.report = report
        self.objects = {}
        self.collections = {}
        self.materials = {}
        self.node_groups = {}
        self.images = {}
        self.textures = {}
        self.fonts = {}
        self.worlds = {}
        self._visited = set()

    # ---- entry ------------------------------------------------------------------

    def build(self):
        for obj in self._scope_objects():
            self.add_object(obj)
        if self.options.include_children:
            for obj in list(self.objects.values()):
                for child in obj.children_recursive:
                    self.add_object(child)
        if self.options.world and self.context.scene.world is not None:
            self.visit(self.context.scene.world)
        if self.options.collections:
            for obj in list(self.objects.values()):
                for collection in obj.users_collection:
                    self._add_collection_chain(collection)
        return self

    def _scope_objects(self):
        scope = self.options.scope
        context = self.context
        if scope == opt.SCOPE_SELECTED:
            return list(context.selected_objects)
        if scope == opt.SCOPE_VISIBLE:
            return [obj for obj in context.view_layer.objects if obj.visible_get()]
        if scope == opt.SCOPE_COLLECTION:
            collection = context.collection or context.scene.collection
            return list(collection.all_objects)
        return list(context.scene.objects)

    # ---- objects ----------------------------------------------------------------

    def add_object(self, obj):
        pointer = obj.as_pointer()
        if pointer in self.objects:
            return
        if obj.type not in NATIVE_TYPES and obj.type not in CONVERTIBLE_TYPES:
            self.report.warn("%s: object type %s is not supported, skipped" % (obj.name, obj.type))
            return
        self.objects[pointer] = obj
        self._visit_object(obj)

    def _dependency_object(self, obj):
        if self.options.include_dependencies:
            self.add_object(obj)

    def _visit_object(self, obj):
        data = obj.data
        if isinstance(data, bpy.types.ID):
            self.visit(data)
        if self.options.materials:
            for slot in obj.material_slots:
                if slot.material is not None:
                    self.visit(slot.material)
        if self.options.modifiers and not self.options.apply_modifiers:
            for modifier in obj.modifiers:
                for idb in iter_ids(modifier):
                    self.visit(idb)
        if self.options.constraints:
            for constraint in obj.constraints:
                self._visit_constraint(constraint)
            if obj.pose is not None:
                for pose_bone in obj.pose.bones:
                    for constraint in pose_bone.constraints:
                        self._visit_constraint(constraint)
        if obj.pose is not None:
            for pose_bone in obj.pose.bones:
                if pose_bone.custom_shape is not None:
                    self._dependency_object(pose_bone.custom_shape)
        if obj.instance_type == "COLLECTION" and obj.instance_collection is not None:
            self._add_instanced_collection(obj.instance_collection)

    def _visit_constraint(self, constraint):
        for idb in iter_ids(constraint):
            self.visit(idb)
        for target in getattr(constraint, "targets", ()):
            if target.target is not None:
                self._dependency_object(target.target)

    # ---- collections ------------------------------------------------------------

    def _add_collection_chain(self, collection):
        """Add ``collection`` and every parent up to the scene root."""
        scene_root = self.context.scene.collection
        if collection == scene_root:
            return
        self.collections.setdefault(collection.as_pointer(), collection)
        for parent in _collection_parents(collection, scene_root):
            self._add_collection_chain(parent)

    def _add_instanced_collection(self, collection):
        self.collections.setdefault(collection.as_pointer(), collection)
        if self.options.include_dependencies:
            for obj in collection.all_objects:
                self.add_object(obj)
            for child in collection.children_recursive:
                self.collections.setdefault(child.as_pointer(), child)

    # ---- other datablocks ---------------------------------------------------------

    def visit(self, idb):
        pointer = idb.as_pointer()
        if pointer in self._visited:
            return
        self._visited.add(pointer)
        if isinstance(idb, bpy.types.Object):
            self._dependency_object(idb)
        elif isinstance(idb, bpy.types.Collection):
            self._add_instanced_collection(idb)
        elif isinstance(idb, bpy.types.Material):
            if self.options.materials:
                self.materials[pointer] = idb
                if self.options.node_trees and idb.node_tree is not None:
                    self._visit_tree(idb.node_tree)
        elif isinstance(idb, bpy.types.NodeTree):
            if self.options.node_trees:
                self.node_groups[pointer] = idb
                self._visit_tree(idb)
        elif isinstance(idb, bpy.types.Image):
            self.images[pointer] = idb
        elif isinstance(idb, bpy.types.Texture):
            self.textures[pointer] = idb
            for child in iter_ids(idb):
                self.visit(child)
        elif isinstance(idb, bpy.types.VectorFont):
            self.fonts[pointer] = idb
        elif isinstance(idb, bpy.types.World):
            self.worlds[pointer] = idb
            if self.options.node_trees and idb.node_tree is not None:
                self._visit_tree(idb.node_tree)
        elif isinstance(idb, (bpy.types.Curve, bpy.types.Mesh, bpy.types.MetaBall)):
            if self.options.materials:
                for material in idb.materials:
                    if material is not None:
                        self.visit(material)
            for child in iter_ids(idb):
                self.visit(child)

    def _visit_tree(self, tree):
        for node in tree.nodes:
            for idb in iter_ids(node):
                self.visit(idb)
            for socket in list(node.inputs) + list(node.outputs):
                value = getattr(socket, "default_value", None)
                if isinstance(value, bpy.types.ID):
                    self.visit(value)
        interface = getattr(tree, "interface", None)
        if interface is not None:
            for item in interface.items_tree:
                value = getattr(item, "default_value", None)
                if isinstance(value, bpy.types.ID):
                    self.visit(value)

    # ---- ordering -----------------------------------------------------------------

    def sorted_node_groups(self):
        """Node groups ordered so that nested groups come first."""
        ordered = []
        done = set()

        def place(tree):
            pointer = tree.as_pointer()
            if pointer in done:
                return
            done.add(pointer)
            for node in tree.nodes:
                child = getattr(node, "node_tree", None)
                if child is not None and child.as_pointer() in self.node_groups:
                    place(child)
            ordered.append(tree)

        for tree in self.node_groups.values():
            place(tree)
        return ordered

    def sorted_collections(self):
        """Collections ordered parents first."""
        scene_root = self.context.scene.collection
        ordered = []
        done = set()

        def place(collection):
            pointer = collection.as_pointer()
            if pointer in done:
                return
            done.add(pointer)
            for parent in _collection_parents(collection, scene_root):
                if parent.as_pointer() in self.collections:
                    place(parent)
            ordered.append(collection)

        for collection in self.collections.values():
            place(collection)
        return ordered


def _collection_parents(collection, scene_root):
    parents = [scene_root] if collection.name in scene_root.children else []
    for candidate in bpy.data.collections:
        if collection.name in candidate.children and candidate.children[collection.name] == collection:
            parents.append(candidate)
    return parents


def collection_parents(collection, scene_root):
    return _collection_parents(collection, scene_root)
