# Changelog

## 1.1.0 – 2026-12-14

Smaller scripts.

- *Skip Defaults* (on by default): settings that still have the value a freshly created datablock,
  modifier, node, socket or constraint gets are left out; enum choices (data types, modes, domains) are
  always written because their defaults change between Blender versions. The test scene's script shrinks
  from 213 KB to 126 KB.
- New *Packed* format: the build code and all geometry are compressed together with lzma into one block,
  while the header, `SETTINGS` and `main()` stay readable (test scene: 42 KB, from 213 KB).
- The *Arrays* option is now called *Format*.
- The panel now lives in the **URage** sidebar tab, together with the other URage add-ons.
- README with screenshots.
- License changed from GPL-3.0-or-later to MIT.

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
