"""Images, fonts, textures, collections and empty shells of node-based IDs."""

import os

import bpy

from .. import options as opt
from ..collect import collection_parents
from ..context import SCENE_ROOT
from ..rna import dump

# Image file formats -> file extension used for embedded images.
FORMAT_EXTENSIONS = {
    "PNG": ".png", "JPEG": ".jpg", "BMP": ".bmp", "TARGA": ".tga", "TARGA_RAW": ".tga",
    "OPEN_EXR": ".exr", "OPEN_EXR_MULTILAYER": ".exr", "HDR": ".hdr", "TIFF": ".tif",
    "WEBP": ".webp", "JPEG2000": ".jp2", "CINEON": ".cin", "DPX": ".dpx", "IRIS": ".rgb",
}
IMAGE_SKIP = frozenset({
    "filepath", "filepath_raw", "source", "packed_file", "colorspace_settings",
    "is_dirty", "has_data", "bindcode", "depth", "size", "resolution", "pixels",
    "frame_duration", "is_float", "channels", "type", "display_aspect", "file_format",
    "generated_width", "generated_height", "generated_type", "generated_color",
    "use_generated_float", "render_slots", "stereo_3d_format", "tiles",
})
GENERATED_PROPS = ("generated_type", "generated_color")
COLLECTION_SKIP = frozenset({"objects", "children", "all_objects", "children_recursive"})
COLLECTION_VISIBILITY = frozenset({"hide_viewport", "hide_render", "hide_select"})
TEXTURE_SKIP = frozenset({"type", "node_tree", "users_material", "users_object_modifier"})


def write_images(ctx):
    for image in ctx.export.images.values():
        _write_image(ctx, image)
        ctx.report.count("images")


def _write_image(ctx, image):
    w = ctx.w
    w.begin_step("Image %s" % image.name, "image_" + image.name)
    entries = dump(image, ctx, skip=IMAGE_SKIP)
    entries.insert(0, ("colorspace", ctx.v(image.colorspace_settings.name)))
    if image.source not in ("FILE", "GENERATED"):
        entries.append(("source", ctx.v(image.source)))
    key = ctx.key(image)
    data = _embedded_bytes(ctx, image)
    if data is not None:
        extension = _image_extension(image)
        w.line("data = %s" % ctx.codec.blob(data, w.indent))
        w.line("_image_embedded(%r, %r, %r, data, %s)" % (key, image.name, extension, ctx.dict_code(entries)))
    elif image.source == "GENERATED":
        for name in GENERATED_PROPS:
            entries.append((name, ctx.v(getattr(image, name))))
        width, height = image.generated_width, image.generated_height
        w.line("_image_generated(%r, %r, %d, %d, %r, %r, %s)" % (
            key, image.name, width, height, image.alpha_mode != "NONE",
            image.use_generated_float, ctx.dict_code(entries)))
        if image.is_dirty:
            ctx.report.warn("image %s: unsaved painting is not exported (save or pack it)" % image.name)
    else:
        path = bpy.path.abspath(image.filepath, library=image.library) if image.filepath else ""
        w.line("_image_file(%r, %r, %r, %s)" % (key, image.name, os.path.normpath(path) if path else "",
                                                 ctx.dict_code(entries)))
    w.end_step()


def _embedded_bytes(ctx, image):
    mode = ctx.options.images
    if mode == opt.IMAGES_REFERENCE:
        return None
    if image.packed_file is not None:
        return bytes(image.packed_file.data)
    if mode == opt.IMAGES_EMBED_ALL and image.source == "FILE" and image.filepath:
        path = bpy.path.abspath(image.filepath, library=image.library)
        if os.path.isfile(path):
            with open(path, "rb") as stream:
                return stream.read()
    return None


def _image_extension(image):
    extension = os.path.splitext(image.filepath or "")[1]
    if extension:
        return extension.lower()
    return FORMAT_EXTENSIONS.get(image.file_format, ".png")


def write_fonts(ctx):
    for font in ctx.export.fonts.values():
        path = ""
        if font.filepath and font.filepath != "<builtin>":
            path = os.path.normpath(bpy.path.abspath(font.filepath, library=font.library))
        ctx.w.begin_step("Font %s" % font.name, "font_" + font.name)
        ctx.w.line("_font(%r, %r, %r)" % (ctx.key(font), font.name, path))
        ctx.w.end_step()


def write_textures(ctx):
    for texture in ctx.export.textures.values():
        w = ctx.w
        w.begin_step("Texture %s" % texture.name, "texture_" + texture.name)
        w.line("tex = _reg('textures', %r, bpy.data.textures.new(%r, %r))" % (
            ctx.key(texture), texture.name, texture.type))
        w.line("_props(tex, %s)" % ctx.dict_code(dump(texture, ctx, skip=TEXTURE_SKIP)))
        w.end_step()


def write_shells(ctx):
    """Create empty materials, node groups and worlds so references resolve early."""
    export = ctx.export
    if not (export.materials or export.node_groups or export.worlds):
        return
    w = ctx.w
    w.begin_step("Create materials, node groups and worlds", "datablock_shells")
    for tree in export.sorted_node_groups():
        w.line("_node_tree(%r, %r, %r)" % (ctx.key(tree), tree.name, tree.bl_idname))
        ctx.report.count("node_groups")
    for material in export.materials.values():
        w.line("_reg('materials', %r, bpy.data.materials.new(%r))" % (ctx.key(material), material.name))
        ctx.report.count("materials")
    for world in export.worlds.values():
        w.line("_reg('worlds', %r, bpy.data.worlds.new(%r))" % (ctx.key(world), world.name))
    w.end_step()


def write_collections(ctx):
    if not ctx.options.collections:
        return
    collections = ctx.export.sorted_collections()
    if not collections:
        return
    w = ctx.w
    scene_root = ctx.scene.collection
    skip = COLLECTION_SKIP if ctx.options.visibility else COLLECTION_SKIP | COLLECTION_VISIBILITY
    w.begin_step("Collections", "collections")
    for collection in collections:
        w.line("_collection(%r, %r, [], %s)" % (
            ctx.key(collection), collection.name, ctx.dict_code(dump(collection, ctx, skip=skip))))
    for collection in collections:
        parents = [ctx.key(parent) if parent != scene_root else SCENE_ROOT
                   for parent in collection_parents(collection, scene_root)
                   if parent == scene_root or parent.as_pointer() in ctx.export.collections]
        if parents:
            w.line("_collection_parents(%r, %r)" % (ctx.key(collection), parents))
    w.end_step()
    ctx.report.count("collections", len(collections))


def object_collection_keys(ctx, obj):
    if not ctx.options.collections:
        return []
    keys = []
    for collection in obj.users_collection:
        if collection == ctx.scene.collection:
            keys.append(SCENE_ROOT)
        elif collection.as_pointer() in ctx.export.collections:
            keys.append(ctx.key(collection))
    return keys
