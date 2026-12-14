
import bpy
import os

# Output file
output_path = os.path.join(
    os.path.expanduser("~"),
    "Desktop",
    "recreate_selected.py"
)

selected = bpy.context.selected_objects

if not selected:
    raise Exception("No objects selected!")

lines = [
    "import bpy",
    "",
    "# Clear scene",
    "bpy.ops.object.select_all(action='SELECT')",
    "bpy.ops.object.delete(use_global=False)",
    "",
]

# Export materials
materials = {}

for obj in selected:
    for mat in obj.data.materials if hasattr(obj.data, "materials") else []:
        if mat and mat.name not in materials:
            materials[mat.name] = mat

for mat in materials.values():
    lines += [
        f"mat = bpy.data.materials.new({mat.name!r})",
        f"mat.diffuse_color = {tuple(mat.diffuse_color)!r}",
        ""
    ]

# Export objects
for obj in selected:
    if obj.type == 'MESH':
        mesh = obj.data

        vertices = [tuple(v.co) for v in mesh.vertices]
        edges = [tuple(e.vertices) for e in mesh.edges]
        faces = [tuple(p.vertices) for p in mesh.polygons]

        lines += [
            f"mesh = bpy.data.meshes.new({(obj.name + '_Mesh')!r})",
            f"mesh.from_pydata({vertices!r}, {edges!r}, {faces!r})",
            "mesh.update()",
            f"obj = bpy.data.objects.new({obj.name!r}, mesh)",
            "bpy.context.collection.objects.link(obj)",
        ]

        for mat in mesh.materials:
            if mat:
                lines.append(
                    f"obj.data.materials.append(bpy.data.materials.get({mat.name!r}))"
                )

    elif obj.type == 'CURVE':
        lines += [
            f"obj = bpy.data.objects.new({obj.name!r}, None)",
            "bpy.context.collection.objects.link(obj)",
        ]

    elif obj.type == 'EMPTY':
        lines += [
            f"obj = bpy.data.objects.new({obj.name!r}, None)",
            "bpy.context.collection.objects.link(obj)",
        ]

    else:
        continue

    lines += [
        f"obj.location = {tuple(obj.location)!r}",
        f"obj.rotation_mode = {obj.rotation_mode!r}",
        f"obj.rotation_euler = {tuple(obj.rotation_euler)!r}",
        f"obj.scale = {tuple(obj.scale)!r}",
        ""
    ]

# Save generated script
with open(output_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

print(f"Exported {len(selected)} selected objects to: {output_path}")
