"""Python API for scripts and other add-ons.

Example::

    import bpy
    from bl_ext.user_default.object_recreator import api   # extension install
    text, report = api.generate_script(bpy.context, scope="SCENE")
    api.write_script(bpy.context, "C:/temp/recreate.py", apply_modifiers=True)
"""

from .core.generator import NothingToExport, generate
from .core.options import ExportOptions, from_settings

__all__ = ("ExportOptions", "NothingToExport", "generate_script", "write_script")


def _options(context, overrides):
    settings = getattr(context.scene, "object_recreator", None)
    if settings is not None:
        return from_settings(settings, **overrides)
    return ExportOptions(**overrides)


def generate_script(context, **overrides):
    """Return ``(script_text, ExportReport)``.

    Options default to the scene's panel settings; any field of
    :class:`ExportOptions` can be overridden as a keyword argument.
    """
    return generate(context, _options(context, overrides))


def write_script(context, filepath, **overrides):
    text, report = generate_script(context, **overrides)
    with open(filepath, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    return report
