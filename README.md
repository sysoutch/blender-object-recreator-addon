# Object Recreator

**by URage** · Blender add-on · Blender 4.2+ (tested on 4.5 LTS, 5.0 and 5.1)

Turns objects into a **standalone Python script that rebuilds them in any Blender**. Send a model as
one `.py` file, keep a scene in version control as code, paste objects into a chat or a bug report,
or move work between Blender versions. The script needs nothing but Blender itself.

![Object Recreator in the URage tab of the 3D viewport sidebar](docs/overview.png)

## What it keeps

| Area | Kept |
|---|---|
| **Meshes** | vertices, edges, faces (exact order), **sharp edges**, smooth/flat shading, UV seams, edge and vertex creases, bevel weights, all UV maps, color attributes (active/render), custom normals, every named attribute (geometry nodes data, material index…), vertex groups with weights, shape keys (relative keys, ranges, vertex groups) |
| **Modifiers** | the complete stack with every setting, **geometry nodes** including their node groups and input values, hook vertices |
| **Materials** | all material settings, full **shader node trees** (frames, groups, color ramps, curves, image textures), node groups with panels, slot links (data/object) |
| **Images** | packed images are embedded in the script, file images are referenced (or embedded with *Embed All*), generated images are regenerated |
| **Objects** | meshes, curves (bezier/poly/NURBS), text, metaballs, lattices, lights, cameras (with depth of field), speakers, light probes, empties (incl. image empties and collection instances), armatures |
| **Armatures** | bones with roll, parents, connections, bone collections, deform flags, pose, bone constraints, bone custom properties |
| **Scene structure** | parenting (incl. bone and vertex parents), collection hierarchy, constraints, custom properties, visibility, the scene camera, optionally the world |
| **Animation** | keyframes (with handles and interpolation) of objects, object data (e.g. light energy) and shape keys; works with Blender 4.4+ slotted actions and older actions |

Surfaces, hair curves and point clouds are written as meshes (*Other Types as Mesh*).

## Install

1. Download `object_recreator-1.1.0.zip` from [Releases](https://github.com/sysoutch/blender-object-recreator-addon/releases/latest) (or build it, see *Build* below).
2. Blender › *Edit › Preferences › Get Extensions* › arrow menu › **Install from Disk…**, pick the zip.

The add-on also installs on older setups as a legacy add-on (*Add-ons › Install…*).

## Use

Open the sidebar (**N**) in the 3D viewport and pick the **URage** tab (the *Object Recreator* panel).

| After an export | Packed format | German interface | File › Export options |
|---|---|---|---|
| <img src="docs/panel.png" alt="Panel after a Compact export" width="200"> | <img src="docs/panel_packed.png" alt="Panel after a Packed export" width="200"> | <img src="docs/panel_german.png" alt="Panel in German" width="200"> | <img src="docs/file_browser.png" alt="Options in the export file browser" width="200"> |

1. **Scope** – what goes into the script: *Selected*, *Visible*, the active *Collection*, or the whole *Scene*.
   With **Dependencies** on, objects the chosen ones need are added automatically (modifier and constraint
   targets, armatures, bevel objects, instanced collections, bone shapes).
2. Pick what to keep. **Modifiers** and **Sharp Edges** (and everything else) are on by default.
3. Export:
   - **Export Script (.py)** – file browser, also under *File › Export › Recreation Script (.py)*
   - **Text Block** – into this .blend's Text Editor
   - **Clipboard** – also in the object right-click menu as *Copy as Recreation Script*
   - **Test in New Scene** – generates the script and runs it in a new scene, so you can compare both side by side

The box under the buttons shows what was exported, the file size and any warnings (things a script
cannot rebuild, such as simulation caches or bound mesh-deform data).

*Test in New Scene* rebuilds everything in a scene called *Recreator Test* and selects the result:

![The test scene rebuilt by the generated script](docs/test_scene.png)

### Running a script

- Text Editor › **Run Script** (Alt+P), or *File › Import › Recreation Script (.py)*
- Command line: `blender --python recreate_scene.py`
- Straight to a .blend: `blender -b --python recreate_scene.py -- result.blend`

Every script starts with a `SETTINGS` block you can edit before running it:

```python
SETTINGS = {
    "collection_mode": 'KEEP',     # KEEP original collections, NEW collection, or ACTIVE collection
    "new_collection_name": 'Recreated',
    "clear_scene": False,          # delete everything in the scene first
    "select_result": True,
    "verbose": False,              # print every setting that could not be applied
}
```

Scripts are tolerant: a setting the running Blender does not know (script made in a newer version)
is skipped and counted, never an error.

## Options

| Section | Option | Default | Meaning |
|---|---|---|---|
| Objects | Modifiers | on | keep the modifier stack |
| | Apply Modifiers | off | write the final mesh instead of the stack |
| | Dependencies / Children | on / off | add needed objects / all children |
| | Collections, Parenting, Constraints, Animation, Custom Props, Visibility | on | |
| | Other Types as Mesh | on | surfaces, hair curves, point clouds as meshes |
| Mesh Data | Sharp Edges, Shading, UV Seams, Creases, UV Maps, Colors, Normals, Vertex Groups, Shape Keys, Attributes | on | |
| Materials | Materials, Node Trees | on | |
| | Images | Embed Packed | *Reference Files*, *Embed Packed* or *Embed All* |
| | World | off | also rebuild the scene's world |
| Script | Format | Compact | *Compact* packs big arrays as compressed text (small, exact); *Readable* writes plain lists; *Packed* compresses all build code and geometry into one block (smallest) |
| | Skip Defaults | on | leave out settings that still have the value a new datablock gets anyway |
| | Float Decimals | 0 | round readable floats (0 = exact) |
| | Target | Original Collections | where the script puts objects |
| | Clear Scene First | off | script deletes all objects in the scene first |
| | Select Result | on | select what was recreated |
| | Note | | extra text for the script header |

### Script size

Measured on the test scene (23 objects of every type, Blender 5.1):

| Format | Skip Defaults on | Skip Defaults off |
|---|---|---|
| Readable | 261 KB | 364 KB |
| Compact | 126 KB | 213 KB |
| Packed | 42 KB | – |

*Packed* keeps the docstring, `SETTINGS` and `main()` as plain text, so the script is still configured
and run the same way; only the build code is unreadable. Export again as *Compact* or *Readable* to
read or edit it. With *Skip Defaults*, a setting is only written when it differs from a freshly created
datablock, modifier, node or constraint of the same type. Turn it off when a script must also set values
whose defaults might differ in another Blender version. Choices such as data types, modes and domains
(enum settings) are always written, because those defaults do change between versions; the tests
rebuild every version's script in 4.5, 5.0 and 5.1 and require the same result as with every value written.

Preferences (*Edit › Preferences › Add-ons › Object Recreator*): default folder, file name pattern
(`{name}` = active object or .blend name), show the text block after export, print warnings to the console.

The interface is translated to German, French, Italian and Spanish (follows Blender's language setting).

## Python API

```python
import bpy
from bl_ext.user_default.object_recreator import api   # legacy install: import object_recreator.api

text, report = api.generate_script(bpy.context, scope="SCENE", apply_modifiers=False)
print(report.summary(), report.warnings)
api.write_script(bpy.context, "C:/temp/recreate.py", encoding="READABLE")
```

Any field of `ExportOptions` (see `object_recreator/core/options.py`) can be passed as a keyword.

## Not exported

Drivers, NLA strips, particle systems and physics caches (cloth, fluid…), multires sculpt levels,
grease pencil objects, light node trees, scene render settings. Deform modifiers that need binding
(Surface Deform, Mesh Deform) are recreated unbound. Each of these shows up as a warning after export.

## Development

```
object_recreator/          the add-on (this folder is what gets zipped)
  core/                    script generation, independent of the UI
    runtime.py             helpers copied into every generated script
    generator.py           order of the build steps
    exporters/             one module per kind of data
  operators.py, ui.py, properties.py, preferences.py, translations.py
tests/                     round-trip, cross-version, render and UI tests
```

Tests (each prints `RESULT` lines and exits non-zero on failure):

```
blender -b --factory-startup --python tests/run_roundtrip.py        # export, rebuild, compare everything
blender -b --factory-startup --python tests/run_cross_version.py    # run scripts made by other versions
blender -b --factory-startup --python tests/run_render_compare.py   # Cycles render of original vs rebuild
blender --factory-startup --python tests/gui_screenshots.py         # UI screenshots into tests/screenshots
```

Build the extension zip:

```
blender --command extension build --source-dir object_recreator --output-dir dist
```

## License

MIT (see [LICENSE](LICENSE)). © 2026 URage · [urage.net](https://urage.net)

Scripts you export with the add-on are yours: use and share them under any terms you like.
