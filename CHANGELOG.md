# Changelog

## 1.0.0 – 2026-12-14

First release as a full add-on (replaces the single `ObjectRecreator.py` script, kept in `legacy/`).

- Sidebar panel (*Recreator* tab), *File › Export/Import* entries, object context menu entry, preferences.
- Export to file, Text Editor block or clipboard; *Test in New Scene* runs the script right away.
- Meshes with every attribute: sharp edges, shading, seams, creases, bevel weights, UV maps, colors,
  custom normals, generic attributes, vertex groups, shape keys.
- Modifiers (incl. geometry nodes and their inputs), constraints, parenting, collections, custom properties.
- Materials with full node trees, node groups with interfaces and panels, images (embedded or referenced), world.
- Curves, text, metaballs, lattices, lights, cameras, speakers, light probes, empties, collection instances,
  armatures with bones, bone collections and pose.
- Keyframe animation, compatible with slotted actions (Blender 4.4+) and older actions.
- Compact (compressed, exact) or readable array encoding; editable `SETTINGS` block in every script.
- Scripts run across Blender versions; unknown settings are skipped instead of failing.
- UI in English, German, French, Italian and Spanish.
- Previously the script deleted every object of the scene before recreating; this is now an opt-in setting.
