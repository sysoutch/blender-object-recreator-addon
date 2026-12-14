"""Builds a demanding test scene that touches every feature of the exporter."""

import math

import bpy
import mathutils

# Mesh edges marked sharp / seam / crease in the test cube.
SHARP_EDGES = (0, 3, 5)
SEAM_EDGES = (1, 2)
CREASE_VALUE = 0.75


def _link(obj, collection=None):
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def _mesh_object(name, primitive, collection=None, **kwargs):
    primitive(**kwargs)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = name + "Mesh"
    if collection is not None:
        for other in list(obj.users_collection):
            other.objects.unlink(obj)
        collection.objects.link(obj)
    return obj


def _uv_sphere_object(name, segments, rings):
    """A UV sphere built from explicit data.

    ``primitive_uv_sphere_add`` does not always produce the same face order in
    Blender 5.x, which breaks comparisons between two separately built scenes.
    """
    import math
    verts = [(0.0, 0.0, 1.0)]
    for ring in range(1, rings):
        theta = math.pi * ring / rings
        for segment in range(segments):
            phi = 2.0 * math.pi * segment / segments
            verts.append((math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta)))
    verts.append((0.0, 0.0, -1.0))
    bottom = len(verts) - 1

    def ring_vertex(ring, segment):
        return 1 + (ring - 1) * segments + segment % segments
    faces = [(0, ring_vertex(1, s), ring_vertex(1, s + 1)) for s in range(segments)]
    for ring in range(1, rings - 1):
        faces += [(ring_vertex(ring, s), ring_vertex(ring + 1, s), ring_vertex(ring + 1, s + 1),
                   ring_vertex(ring, s + 1)) for s in range(segments)]
    faces += [(ring_vertex(rings - 1, s), bottom, ring_vertex(rings - 1, s + 1)) for s in range(segments)]
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(verts, [], faces)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for loop in mesh.loops:
        x, y, z = verts[loop.vertex_index]
        uv_layer.data[loop.index].uv = (0.5 + math.atan2(y, x) / (2.0 * math.pi), 0.5 + z / 2.0)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def _material_full(image):
    mat = bpy.data.materials.new("FullMaterial")
    mat.use_nodes = True
    mat.diffuse_color = (0.2, 0.4, 0.8, 1.0)
    mat.roughness = 0.33
    tree = mat.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["Metallic"].default_value = 0.6

    frame = tree.nodes.new("NodeFrame")
    frame.label = "Texturing"
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = image
    texture.interpolation = "Closest"
    texture.location = (-700, 300)
    texture.parent = frame
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-400, 300)
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements.new(0.5).color = (1.0, 0.1, 0.1, 1.0)
    ramp.color_ramp.elements[0].color = (0.0, 0.2, 0.0, 1.0)
    curves = tree.nodes.new("ShaderNodeRGBCurve")
    curves.location = (-200, 0)
    curves.mapping.curves[3].points.new(0.3, 0.7)
    curves.mapping.update()
    math_node = tree.nodes.new("ShaderNodeMath")
    math_node.operation = "MULTIPLY"
    math_node.inputs[1].default_value = 2.5
    math_node.location = (-400, -200)
    group_node = tree.nodes.new("ShaderNodeGroup")
    group_node.node_tree = _shader_group()
    group_node.location = (-400, -400)
    group_node.inputs["Strength"].default_value = 0.42

    tree.links.new(texture.outputs["Color"], ramp.inputs["Fac"])
    tree.links.new(ramp.outputs["Color"], curves.inputs["Color"])
    tree.links.new(curves.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(texture.outputs["Alpha"], math_node.inputs[0])
    tree.links.new(math_node.outputs[0], group_node.inputs["Strength"])
    tree.links.new(group_node.outputs["Result"], bsdf.inputs["Roughness"])
    return mat


def _shader_group():
    group = bpy.data.node_groups.get("ShaderHelper")
    if group is not None:
        return group
    group = bpy.data.node_groups.new("ShaderHelper", "ShaderNodeTree")
    group.interface.new_socket("Strength", in_out="INPUT", socket_type="NodeSocketFloat")
    panel = group.interface.new_panel("Extra")
    bias = group.interface.new_socket("Bias", in_out="INPUT", socket_type="NodeSocketFloat")
    group.interface.move_to_parent(bias, panel, 0)
    group.interface.new_socket("Result", in_out="OUTPUT", socket_type="NodeSocketFloat")
    inputs = group.nodes.new("NodeGroupInput")
    outputs = group.nodes.new("NodeGroupOutput")
    outputs.location = (400, 0)
    add = group.nodes.new("ShaderNodeMath")
    add.operation = "ADD"
    add.location = (200, 0)
    group.links.new(inputs.outputs["Strength"], add.inputs[0])
    group.links.new(inputs.outputs["Bias"], add.inputs[1])
    group.links.new(add.outputs[0], outputs.inputs["Result"])
    return group


def _geometry_group(material, target):
    group = bpy.data.node_groups.new("ScatterGN", "GeometryNodeTree")
    group.is_modifier = True
    iface = group.interface
    iface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    iface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    offset = iface.new_socket("Offset", in_out="INPUT", socket_type="NodeSocketFloat")
    offset.default_value = 0.1
    offset.min_value = 0.0
    iface.new_socket("Iterations", in_out="INPUT", socket_type="NodeSocketInt")
    iface.new_socket("Target", in_out="INPUT", socket_type="NodeSocketObject")
    iface.new_socket("Material", in_out="INPUT", socket_type="NodeSocketMaterial")
    nodes, links = group.nodes, group.links
    group_in = nodes.new("NodeGroupInput")
    group_out = nodes.new("NodeGroupOutput")
    group_out.location = (1400, 0)

    repeat_in = nodes.new("GeometryNodeRepeatInput")
    repeat_out = nodes.new("GeometryNodeRepeatOutput")
    repeat_in.pair_with_output(repeat_out)
    repeat_in.location, repeat_out.location = (200, 0), (700, 0)
    extrude = nodes.new("GeometryNodeExtrudeMesh")
    extrude.location = (450, 0)
    links.new(group_in.outputs["Geometry"], repeat_in.inputs["Geometry"])
    links.new(group_in.outputs["Iterations"], repeat_in.inputs["Iterations"])
    links.new(repeat_in.outputs["Geometry"], extrude.inputs["Mesh"])
    links.new(group_in.outputs["Offset"], extrude.inputs["Offset Scale"])
    links.new(extrude.outputs["Mesh"], repeat_out.inputs["Geometry"])

    info = nodes.new("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    info.location = (700, -300)
    links.new(group_in.outputs["Target"], info.inputs["Object"])
    join = nodes.new("GeometryNodeJoinGeometry")
    join.location = (950, 0)
    links.new(repeat_out.outputs["Geometry"], join.inputs[0])
    links.new(info.outputs["Geometry"], join.inputs[0])
    set_material = nodes.new("GeometryNodeSetMaterial")
    set_material.location = (1150, 0)
    links.new(join.outputs[0], set_material.inputs["Geometry"])
    links.new(group_in.outputs["Material"], set_material.inputs["Material"])
    links.new(set_material.outputs[0], group_out.inputs["Geometry"])

    capture = nodes.new("GeometryNodeCaptureAttribute")
    capture.location = (950, -300)
    switch = nodes.new("GeometryNodeIndexSwitch")
    switch.index_switch_items.new()
    switch.location = (950, -500)
    return group


def _set_gn_input(modifier, name, value):
    for item in modifier.node_group.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name == name:
            modifier[item.identifier] = value
            return
    raise KeyError(name)


def build(reset=True):
    if reset:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 40

    props = bpy.data.collections.new("Props")
    scene.collection.children.link(props)
    nested = bpy.data.collections.new("Nested")
    props.children.link(nested)
    nested.color_tag = "COLOR_04"
    instanced = bpy.data.collections.new("Instanced")
    scene.collection.children.link(instanced)
    instanced.instance_offset = (0.5, 0.0, 0.0)

    image = bpy.data.images.new("CheckerTex", 32, 32, alpha=True)
    image.generated_type = "COLOR_GRID"
    image.pack()
    mat_full = _material_full(image)
    mat_simple = bpy.data.materials.new("SimpleRed")
    mat_simple.diffuse_color = (1.0, 0.0, 0.0, 1.0)
    mat_object = bpy.data.materials.new("ObjectLinked")
    mat_object.use_nodes = True
    mat_object.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.1, 0.9, 0.1, 1.0)

    # ---- hero cube: every mesh feature ------------------------------------------------
    root = _link(bpy.data.objects.new("Root", None), props)
    root.empty_display_type = "ARROWS"
    root.location = (0.0, 0.0, 1.0)
    root.rotation_euler = (0.0, 0.0, math.radians(20))

    cube = _mesh_object("HeroCube", bpy.ops.mesh.primitive_cube_add, props, size=1.0)
    mesh = cube.data
    for index in SHARP_EDGES:
        mesh.edges[index].use_edge_sharp = True
    for index in SEAM_EDGES:
        mesh.edges[index].use_seam = True
    crease = mesh.attributes.new("crease_edge", "FLOAT", "EDGE")
    crease.data[4].value = CREASE_VALUE
    mesh.polygons[0].use_smooth = True
    mesh.polygons[1].use_smooth = True
    mesh.uv_layers.new(name="SecondUV")
    mesh.uv_layers["SecondUV"].data[0].uv = (0.25, 0.75)
    colors = mesh.color_attributes.new("Paint", "BYTE_COLOR", "CORNER")
    for index, element in enumerate(colors.data):
        element.color = (index / 24.0, 0.5, 1.0 - index / 24.0, 1.0)
    point_colors = mesh.color_attributes.new("Heat", "FLOAT_COLOR", "POINT")
    point_colors.data[3].color = (2.0, 0.5, 0.25, 1.0)
    mesh.color_attributes.active_color_name = "Heat"
    weights = mesh.attributes.new("weightmap", "FLOAT", "POINT")
    weights.data.foreach_set("value", [index * 0.1 for index in range(8)])
    flags = mesh.attributes.new("is_top", "BOOLEAN", "FACE")
    flags.data[5].value = True
    ids = mesh.attributes.new("part_id", "INT", "FACE")
    ids.data.foreach_set("value", [7, 1, 2, 3, 4, 5])
    vectors = mesh.attributes.new("direction", "FLOAT_VECTOR", "CORNER")
    vectors.data[2].vector = (0.1, 0.2, 0.3)
    mesh.materials.append(mat_full)
    mesh.materials.append(mat_simple)
    mesh.polygons[2].material_index = 1
    group_a = cube.vertex_groups.new(name="Top")
    group_a.add([0, 1, 2, 3], 0.8, "REPLACE")
    group_b = cube.vertex_groups.new(name="Gradient")
    for index in range(8):
        group_b.add([index], index / 7.0, "REPLACE")
    group_b.lock_weight = True
    cube.shape_key_add(name="Basis")
    stretch = cube.shape_key_add(name="Stretch")
    stretch.data[0].co.z += 0.5
    stretch.slider_max = 2.0
    stretch.value = 1.3
    squash = cube.shape_key_add(name="Squash", from_mix=False)
    squash.data[6].co.x -= 0.3
    squash.relative_key = stretch
    squash.vertex_group = "Top"
    bevel = cube.modifiers.new("Bevel", "BEVEL")
    bevel.width = 0.07
    bevel.segments = 3
    bevel.limit_method = "WEIGHT"
    sub = cube.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.show_render = False
    cube.parent = root
    cube.matrix_parent_inverse = root.matrix_world.inverted()
    cube.location = (2.0, 0.5, 0.0)
    cube.rotation_mode = "XYZ"
    cube.rotation_euler = (0.1, 0.2, 0.3)
    cube.scale = (1.0, 1.5, 0.75)
    cube["asset_id"] = 1234
    cube["tags"] = "hero,prop"
    cube["tint"] = [0.5, 0.25, 1.0]
    cube.pass_index = 3
    cube.keyframe_insert("location", frame=1)
    cube.location.x += 3.0
    cube.keyframe_insert("location", frame=30)
    cube.location.x -= 3.0
    scene.frame_set(1)

    # Linked duplicate sharing the hero mesh, with an object-linked material slot.
    twin = _link(bpy.data.objects.new("HeroTwin", mesh), nested)
    twin.location = (-3.0, 0.0, 0.0)
    twin.material_slots[1].link = "OBJECT"
    twin.material_slots[1].material = mat_object
    scene.collection.objects.link(twin)  # in two collections

    # ---- geometry nodes ----------------------------------------------------------------
    target = _link(bpy.data.objects.new("GNTarget", None))
    target.location = (0.0, 4.0, 0.0)
    monkey = _mesh_object("GNMonkey", bpy.ops.mesh.primitive_monkey_add)
    monkey.location = (0.0, -4.0, 0.0)
    smooth = bpy.data.meshes["GNMonkeyMesh"]
    smooth.shade_smooth()
    gn = monkey.modifiers.new("Scatter", "NODES")
    gn.node_group = _geometry_group(mat_simple, target)
    _set_gn_input(gn, "Offset", 0.05)
    _set_gn_input(gn, "Iterations", 2)
    _set_gn_input(gn, "Target", target)
    _set_gn_input(gn, "Material", mat_simple)

    # ---- curves and text ------------------------------------------------------------------
    profile = bpy.data.curves.new("ProfileCurve", "CURVE")
    profile.dimensions = "2D"
    circle = profile.splines.new("NURBS")
    circle.points.add(3)
    for point, co in zip(circle.points, ((0.1, 0, 0, 1), (0, 0.1, 0, 1), (-0.1, 0, 0, 1), (0, -0.1, 0, 1))):
        point.co = co
    circle.use_cyclic_u = True
    circle.order_u = 3
    profile_obj = _link(bpy.data.objects.new("Profile", profile))
    profile_obj.hide_set(True)
    path = bpy.data.curves.new("PathCurve", "CURVE")
    path.dimensions = "3D"
    path.bevel_mode = "OBJECT"
    path.bevel_object = profile_obj
    path.resolution_u = 6
    spline = path.splines.new("BEZIER")
    spline.bezier_points.add(2)
    for index, point in enumerate(spline.bezier_points):
        point.co = (index * 2.0, math.sin(index), index * 0.3)
        point.handle_left_type = "AUTO"
        point.handle_right_type = "VECTOR" if index == 1 else "AUTO"
        point.radius = 1.0 + index * 0.5
        point.tilt = index * 0.2
    path.materials.append(mat_simple)
    _link(bpy.data.objects.new("Path", path)).location = (5.0, 0.0, 0.0)
    text = bpy.data.curves.new("Label", "FONT")
    text.body = "URage"
    text.size = 0.8
    text.extrude = 0.05
    text.align_x = "CENTER"
    text_obj = _link(bpy.data.objects.new("LabelText", text))
    text_obj.location = (0.0, 0.0, 3.0)

    # ---- armature ----------------------------------------------------------------------------
    arm_data = bpy.data.armatures.new("RigData")
    rig = _link(bpy.data.objects.new("Rig", arm_data))
    rig.location = (-6.0, 0.0, 0.0)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = arm_data.edit_bones
    b_root = bones.new("root")
    b_root.head, b_root.tail = (0, 0, 0), (0, 0, 1)
    b_mid = bones.new("mid")
    b_mid.head, b_mid.tail = (0, 0, 1), (0, 0.2, 2)
    b_mid.roll = 0.4
    b_mid.parent = b_root
    b_mid.use_connect = True
    b_tip = bones.new("tip")
    b_tip.head, b_tip.tail = (0, 0.2, 2), (0, 0.2, 2.8)
    b_tip.parent = b_mid
    b_tip.use_deform = False
    bpy.ops.object.mode_set(mode="OBJECT")
    collection = arm_data.collections.new("Deform")
    collection.assign(arm_data.bones["root"])
    collection.assign(arm_data.bones["mid"])
    rig.pose.bones["mid"].rotation_mode = "XYZ"
    rig.pose.bones["mid"].rotation_euler = (0.3, 0.0, 0.0)
    rig.pose.bones["tip"]["stretch"] = 0.5
    ik = rig.pose.bones["tip"].constraints.new("IK")
    ik.target = target
    ik.chain_count = 2
    ik.influence = 0.5
    skinned = _mesh_object("Skinned", bpy.ops.mesh.primitive_cylinder_add, vertices=8, depth=2.5)
    skinned.location = (-6.0, 0.0, 1.25)
    for bone_name in ("root", "mid"):
        group = skinned.vertex_groups.new(name=bone_name)
        group.add([v.index for v in skinned.data.vertices if (v.co.z > 0) == (bone_name == "mid")], 1.0, "REPLACE")
    armature_mod = skinned.modifiers.new("Armature", "ARMATURE")
    armature_mod.object = rig
    skinned.parent = rig
    skinned.matrix_parent_inverse = rig.matrix_world.inverted()

    # ---- lights, camera, constraints -------------------------------------------------------
    spot_data = bpy.data.lights.new("SpotData", "SPOT")
    spot_data.energy = 750.0
    spot_data.spot_size = 0.8
    spot_data.color = (1.0, 0.9, 0.7)
    spot = _link(bpy.data.objects.new("Spot", spot_data))
    spot.location = (4.0, -4.0, 6.0)
    spot_data.keyframe_insert("energy", frame=1)
    spot_data.energy = 100.0
    spot_data.keyframe_insert("energy", frame=20)
    track = spot.constraints.new("TRACK_TO")
    track.target = cube
    cam_data = bpy.data.cameras.new("CamData")
    cam_data.lens = 35.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = cube
    cam_data.dof.aperture_fstop = 1.4
    cam = _link(bpy.data.objects.new("Cam", cam_data))
    cam.location = (0.0, -12.0, 4.0)
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = mathutils.Euler((math.radians(75), 0, 0)).to_quaternion()
    scene.camera = cam

    # ---- lattice, metaball, instancing, hidden --------------------------------------------
    lattice_data = bpy.data.lattices.new("LatticeData")
    lattice_data.points_u = 3
    lattice_data.interpolation_type_u = "KEY_LINEAR"
    lattice = _link(bpy.data.objects.new("Lattice", lattice_data))
    lattice.location = (8.0, 4.0, 0.0)
    lattice_data.points[1].co_deform.z += 0.4
    deformed = _uv_sphere_object("LatticeSphere", segments=12, rings=6)
    deformed.location = (8.0, 4.0, 0.0)
    lattice_mod = deformed.modifiers.new("Lattice", "LATTICE")
    lattice_mod.object = lattice

    meta_data = bpy.data.metaballs.new("MetaData")
    element = meta_data.elements.new()
    element.radius = 1.2
    second = meta_data.elements.new(type="CAPSULE")
    second.co = (1.0, 0.0, 0.0)
    second.size_x = 0.6
    _link(bpy.data.objects.new("Meta", meta_data)).location = (-4.0, 5.0, 0.0)

    pillar = _mesh_object("Pillar", bpy.ops.mesh.primitive_cylinder_add, instanced, vertices=6)
    pillar.hide_render = True
    holder = _link(bpy.data.objects.new("PillarInstance", None))
    holder.instance_type = "COLLECTION"
    holder.instance_collection = instanced
    holder.location = (0.0, 8.0, 0.0)

    hidden = _mesh_object("HiddenCone", bpy.ops.mesh.primitive_cone_add)
    hidden.location = (3.0, 6.0, 0.0)
    hidden.hide_set(True)
    hidden.display_type = "WIRE"

    # ---- speaker, light probe, image empty, hook, vertex parent, child-of -------------------
    speaker_data = bpy.data.speakers.new("SpeakerData")
    speaker_data.volume = 0.6
    speaker_data.pitch = 1.2
    _link(bpy.data.objects.new("Speaker", speaker_data)).location = (-8.0, -3.0, 0.0)
    probe_type = "SPHERE" if bpy.app.version >= (4, 1, 0) else "CUBEMAP"
    probe_data = bpy.data.lightprobes.new("ProbeData", probe_type)
    probe_data.influence_distance = 3.5
    _link(bpy.data.objects.new("Probe", probe_data)).location = (-8.0, 3.0, 1.0)
    reference = _link(bpy.data.objects.new("Reference", None))
    reference.empty_display_type = "IMAGE"
    reference.data = image
    reference.empty_display_size = 2.0
    reference.location = (0.0, 10.0, 1.0)
    hook = hidden.modifiers.new("Hook", "HOOK")
    hook.object = target
    hook.vertex_indices_set([0, 1])
    hook.strength = 0.5
    marker = _link(bpy.data.objects.new("VertexChild", None))
    marker.parent = hidden
    marker.parent_type = "VERTEX"
    marker.parent_vertices = (0, 0, 0)
    follower = _link(bpy.data.objects.new("Follower", None))
    child_of = follower.constraints.new("CHILD_OF")
    child_of.target = root
    child_of.use_scale_x = False

    world = bpy.data.worlds.new("TestWorld")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.05, 0.1, 0.2, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.7
    scene.world = world

    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = cube
    return scene
