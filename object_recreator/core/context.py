"""Shared state passed to every exporter while one script is generated."""

from .codec import ArrayCodec
from .defaults import Baselines
from .pyfmt import Formatter
from .rna import id_kind
from .writer import INDENT, ScriptWriter

# Key used in generated scripts for the scene's master collection.
SCENE_ROOT = "__SCENE_ROOT__"
# Longest dict literal kept on one line.
INLINE_DICT_WIDTH = 100


class ExportContext:
    def __init__(self, context, options, export, report):
        self.context = context
        self.scene = context.scene
        self.options = options
        self.export = export
        self.report = report
        self.fmt = Formatter(options.float_precision)
        self.codec = ArrayCodec(self.fmt, options.encoding)
        self.w = ScriptWriter()
        self.depsgraph = context.evaluated_depsgraph_get()
        # Object pointer -> key of the mesh written for it (evaluated meshes).
        self.object_data_keys = {}
        # ((kind, key[, attribute]), entries) written once all objects exist.
        self.deferred = []
        # Line range compressed by the Packed format (set by the generator).
        self.pack_start = self.pack_end = 0
        # Fresh instances to compare against when default values are left out.
        self.baselines = Baselines() if options.skip_defaults else None

    def baseline(self, struct):
        """Fresh instance like ``struct`` (or None: write every value)."""
        if self.baselines is None:
            return None
        return self.baselines.find(struct)

    def close(self):
        if self.baselines is not None:
            self.baselines.close()

    # ---- references ---------------------------------------------------------

    def key(self, idb):
        if idb == self.scene.collection:
            return SCENE_ROOT
        return idb.name

    def ref(self, idb):
        """Source code that resolves ``idb`` in the generated script."""
        if idb is None:
            return "None"
        if idb == self.scene.collection:
            return "_ref('collections', %r)" % SCENE_ROOT
        kind = id_kind(idb)
        if kind is None:
            return None
        return "_ref(%r, %r)" % (kind, self.key(idb))

    # ---- literals -------------------------------------------------------------

    def v(self, value):
        return self.fmt.value(value)

    def assign(self, name, values, typecode):
        """Write ``name = <array>`` and return ``name``."""
        self.w.line("%s = %s" % (name, self.codec.encode(values, typecode, self.w.indent)))
        return name

    def array(self, values, typecode):
        return self.codec.encode(values, typecode, self.w.indent)

    def dict_code(self, entries, extra_depth=0):
        if not entries:
            return "{}"
        indent = self.w.indent + INDENT * extra_depth
        single = "{" + ", ".join("%r: %s" % (key, code) for key, code in entries) + "}"
        if len(single) + len(indent) <= INLINE_DICT_WIDTH and "\n" not in single:
            return single
        inner = indent + INDENT
        body = "".join("%s%r: %s,\n" % (inner, key, code) for key, code in entries)
        return "{\n" + body + indent + "}"
