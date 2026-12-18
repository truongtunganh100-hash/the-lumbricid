import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix, Quaternion

OUT_DIR = r"c:\Users\Administrator\Downloads\the Lumbricid expeditional world\blender_character"
TEX_PATH = os.path.join(OUT_DIR, "textures", "face_atlas.png")
BLEND_PATH = os.path.join(OUT_DIR, "puppy_girl_character.blend")
GLB_PATH = os.path.join(OUT_DIR, "puppy_girl_character.glb")
SCRATCH_DIR = r"C:\Users\Administrator\.gemini\antigravity\brain\d1e9251f-fa29-4706-9338-c47e5fbada64\scratch"


def srgb_to_linear(c):
    """Convert 0-255 sRGB tuple to linear RGBA for Blender."""
    out = []
    for ch in c:
        v = ch / 255.0
        if v <= 0.04045:
            out.append(v / 12.92)
        else:
            out.append(((v + 0.055) / 1.055) ** 2.4)
    return (out[0], out[1], out[2], 1.0)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)


def get_or_create_collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def make_ao_material(
    name, rgb255, shadow_rgb255=None, ao_dist=0.10, ao_strength=0.65,
    roughness=0.88, specular=0.05, metallic=0.0, emission_strength=0.0,
    z_grad_range=None, z_grad_rgb255=None, cel_shading=True, rim_strength=0.14
):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links

    bsdf = nodes.get("Principled BSDF")
    lin = srgb_to_linear(rgb255)
    mat.diffuse_color = lin
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Specular IOR Level"].default_value = specular
    bsdf.inputs["Metallic"].default_value = metallic

    if emission_strength > 0.0:
        bsdf.inputs["Base Color"].default_value = lin
        bsdf.inputs["Emission Color"].default_value = lin
        bsdf.inputs["Emission Strength"].default_value = emission_strength
        return mat

    if shadow_rgb255 is None:
        bsdf.inputs["Base Color"].default_value = lin
        return mat

    lit_socket = None
    if z_grad_range is not None and z_grad_rgb255 is not None:
        geom = nodes.new("ShaderNodeNewGeometry")
        geom.location = (-1050, 260)
        sep = nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-860, 260)
        links.new(geom.outputs["Position"], sep.inputs["Vector"])

        map_r = nodes.new("ShaderNodeMapRange")
        map_r.location = (-660, 260)
        map_r.inputs["From Min"].default_value = z_grad_range[0]
        map_r.inputs["From Max"].default_value = z_grad_range[1]
        links.new(sep.outputs["Z"], map_r.inputs["Value"])

        mix_grad = nodes.new("ShaderNodeMix")
        mix_grad.data_type = 'RGBA'
        mix_grad.location = (-460, 200)
        mix_grad.inputs["A"].default_value = srgb_to_linear(z_grad_rgb255)
        mix_grad.inputs["B"].default_value = lin
        links.new(map_r.outputs["Result"], mix_grad.inputs["Factor"])
        lit_socket = mix_grad.outputs["Result"]

    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.only_local = True
    ao.location = (-860, -40)
    ao.inputs["Distance"].default_value = ao_dist

    ramp_ao = nodes.new("ShaderNodeValToRGB")
    ramp_ao.location = (-640, -40)
    ramp_ao.color_ramp.elements[0].position = max(0.0, 1.0 - ao_strength)
    ramp_ao.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_ao.color_ramp.elements[1].position = 1.0
    ramp_ao.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(ao.outputs["AO"], ramp_ao.inputs["Fac"])

    shadow_lin = srgb_to_linear(shadow_rgb255)
    mix_glb = nodes.new("ShaderNodeMix")
    mix_glb.data_type = 'RGBA'
    mix_glb.location = (-380, 140)
    mix_glb.inputs["A"].default_value = shadow_lin
    if lit_socket is not None:
        links.new(lit_socket, mix_glb.inputs["B"])
    else:
        mix_glb.inputs["B"].default_value = lin
    links.new(ramp_ao.outputs["Color"], mix_glb.inputs["Factor"])
    links.new(mix_glb.outputs["Result"], bsdf.inputs["Base Color"])

    if not cel_shading:
        return mat

    # Stylized 2D WuWa Anime Cel + Cool Crevice AO + Crisp Fresnel Rim (via Emission on Principled BSDF!)
    diff = nodes.new("ShaderNodeBsdfDiffuse")
    diff.location = (-1050, -300)
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    diff.inputs["Roughness"].default_value = 1.0

    s2r = nodes.new("ShaderNodeShaderToRGB")
    s2r.location = (-860, -300)
    links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])

    bw = nodes.new("ShaderNodeRGBToBW")
    bw.location = (-680, -300)
    links.new(s2r.outputs["Color"], bw.inputs["Color"])

    # Combine key directional light + local AO before crisp-soft 2-band WuWa cel ramp
    mul_ao = nodes.new("ShaderNodeMath")
    mul_ao.operation = 'MULTIPLY'
    mul_ao.location = (-460, -240)
    links.new(bw.outputs["Val"], mul_ao.inputs[0])
    links.new(ramp_ao.outputs["Color"], mul_ao.inputs[1])

    ramp_cel = nodes.new("ShaderNodeValToRGB")
    ramp_cel.location = (-280, -240)
    ramp_cel.color_ramp.elements[0].position = 0.20
    ramp_cel.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_cel.color_ramp.elements[1].position = 0.34
    ramp_cel.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(mul_ao.outputs["Value"], ramp_cel.inputs["Fac"])

    mix_cel = nodes.new("ShaderNodeMix")
    mix_cel.data_type = 'RGBA'
    mix_cel.location = (-40, -140)
    mix_cel.inputs["A"].default_value = shadow_lin
    if lit_socket is not None:
        links.new(lit_socket, mix_cel.inputs["B"])
    else:
        mix_cel.inputs["B"].default_value = lin
    links.new(ramp_cel.outputs["Color"], mix_cel.inputs["Factor"])

    if rim_strength > 0.0:
        lw = nodes.new("ShaderNodeLayerWeight")
        lw.location = (-460, -480)
        lw.inputs["Blend"].default_value = 0.35

        ramp_rim = nodes.new("ShaderNodeValToRGB")
        ramp_rim.location = (-260, -480)
        ramp_rim.color_ramp.elements[0].position = 0.62
        ramp_rim.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        ramp_rim.color_ramp.elements[1].position = 0.78
        ramp_rim.color_ramp.elements[1].color = (rim_strength, rim_strength, rim_strength, 1.0)
        links.new(lw.outputs["Facing"], ramp_rim.inputs["Fac"])

        mix_rim = nodes.new("ShaderNodeMix")
        mix_rim.data_type = 'RGBA'
        mix_rim.location = (160, -200)
        mix_rim.inputs["B"].default_value = srgb_to_linear((244, 240, 255))
        links.new(mix_cel.outputs["Result"], mix_rim.inputs["A"])
        links.new(ramp_rim.outputs["Color"], mix_rim.inputs["Factor"])
        links.new(mix_rim.outputs["Result"], bsdf.inputs["Emission Color"])
    else:
        links.new(mix_cel.outputs["Result"], bsdf.inputs["Emission Color"])

    bsdf.inputs["Emission Strength"].default_value = 0.56
    return mat


def create_face_material(rig_obj):
    mat = bpy.data.materials.new(name="Mat_Face")
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links

    bsdf = nodes.get("Principled BSDF")
    skin_lin = srgb_to_linear((250, 234, 241))
    mat.diffuse_color = skin_lin
    bsdf.inputs["Roughness"].default_value = 0.94
    bsdf.inputs["Specular IOR Level"].default_value = 0.02

    img = bpy.data.images.load(TEX_PATH, check_existing=True)
    img.colorspace_settings.name = "sRGB"

    tex_coord = nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-950, 100)

    expr_val = nodes.new("ShaderNodeValue")
    expr_val.name = "Expression_Index"
    expr_val.label = "Expression Index (0-7)"
    expr_val.location = (-950, -180)
    expr_val.outputs[0].default_value = 0.0

    drv = expr_val.outputs[0].driver_add("default_value").driver
    drv.type = 'SCRIPTED'
    var = drv.variables.new()
    var.name = "expr"
    var.type = 'SINGLE_PROP'
    var.targets[0].id_type = 'OBJECT'
    var.targets[0].id = rig_obj
    var.targets[0].data_path = '["expression"]'
    drv.expression = "max(0, min(7, int(expr)))"

    floor_n = nodes.new("ShaderNodeMath")
    floor_n.operation = 'FLOOR'
    floor_n.location = (-750, -180)
    links.new(expr_val.outputs[0], floor_n.inputs[0])

    mod_n = nodes.new("ShaderNodeMath")
    mod_n.operation = 'MODULO'
    mod_n.location = (-560, -80)
    mod_n.inputs[1].default_value = 4.0
    links.new(floor_n.outputs[0], mod_n.inputs[0])

    mul_u = nodes.new("ShaderNodeMath")
    mul_u.operation = 'MULTIPLY'
    mul_u.location = (-380, -80)
    mul_u.inputs[1].default_value = 0.25
    links.new(mod_n.outputs[0], mul_u.inputs[0])

    div_n = nodes.new("ShaderNodeMath")
    div_n.operation = 'DIVIDE'
    div_n.location = (-560, -260)
    div_n.inputs[1].default_value = 4.0
    links.new(floor_n.outputs[0], div_n.inputs[0])

    row_n = nodes.new("ShaderNodeMath")
    row_n.operation = 'FLOOR'
    row_n.location = (-380, -260)
    links.new(div_n.outputs[0], row_n.inputs[0])

    mul_v = nodes.new("ShaderNodeMath")
    mul_v.operation = 'MULTIPLY'
    mul_v.location = (-200, -260)
    mul_v.inputs[1].default_value = -0.5
    links.new(row_n.outputs[0], mul_v.inputs[0])

    comb = nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-20, -160)
    links.new(mul_u.outputs[0], comb.inputs["X"])
    links.new(mul_v.outputs[0], comb.inputs["Y"])

    vec_add = nodes.new("ShaderNodeVectorMath")
    vec_add.operation = 'ADD'
    vec_add.location = (180, 40)
    links.new(tex_coord.outputs["UV"], vec_add.inputs[0])
    links.new(comb.outputs["Vector"], vec_add.inputs[1])

    tex_node = nodes.new("ShaderNodeTexImage")
    tex_node.image = img
    tex_node.interpolation = 'Closest'
    tex_node.extension = 'CLIP'
    tex_node.location = (380, 40)
    links.new(vec_add.outputs["Vector"], tex_node.inputs["Vector"])
    links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])

    # Clean 2D anime face shading: preserve hair-cast brow AO while removing harsh low-poly cheek triangle creases!
    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.only_local = False
    ao.location = (180, -220)
    ao.inputs["Distance"].default_value = 0.08

    ramp_ao = nodes.new("ShaderNodeValToRGB")
    ramp_ao.location = (360, -220)
    ramp_ao.color_ramp.elements[0].position = 0.45
    ramp_ao.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_ao.color_ramp.elements[1].position = 0.92
    ramp_ao.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    links.new(ao.outputs["AO"], ramp_ao.inputs["Fac"])

    tint_shadow = nodes.new("ShaderNodeMix")
    tint_shadow.data_type = 'RGBA'
    tint_shadow.blend_type = 'MULTIPLY'
    tint_shadow.location = (580, -80)
    tint_shadow.inputs["Factor"].default_value = 1.0
    tint_shadow.inputs["B"].default_value = srgb_to_linear((224, 198, 222))
    links.new(tex_node.outputs["Color"], tint_shadow.inputs["A"])

    mix_face = nodes.new("ShaderNodeMix")
    mix_face.data_type = 'RGBA'
    mix_face.location = (760, 40)
    links.new(ramp_ao.outputs["Color"], mix_face.inputs["Factor"])
    links.new(tint_shadow.outputs["Result"], mix_face.inputs["A"])
    links.new(tex_node.outputs["Color"], mix_face.inputs["B"])

    links.new(mix_face.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.64
    return mat


def create_materials(rig_obj):
    return {
        "face": create_face_material(rig_obj),
        "skin": make_ao_material("Mat_Skin", (248, 228, 236), shadow_rgb255=(224, 194, 214), ao_dist=0.08, ao_strength=0.56, roughness=0.90, specular=0.04, rim_strength=0.08),
        "hair": make_ao_material(
            "Mat_Hair_White", (246, 243, 255), shadow_rgb255=(198, 190, 226),
            ao_dist=0.12, ao_strength=0.64, roughness=0.88, specular=0.05,
            z_grad_range=(1.12, 1.38), z_grad_rgb255=(226, 220, 248), rim_strength=0.14
        ),
        "ear": make_ao_material("Mat_Dark_Ear", (54, 48, 68), shadow_rgb255=(30, 25, 42), ao_dist=0.09, ao_strength=0.62, roughness=0.88, specular=0.08, rim_strength=0.15),
        "accent": make_ao_material("Mat_Dark_Accent", (36, 30, 46), shadow_rgb255=(22, 18, 30), roughness=0.80, specular=0.10, rim_strength=0.10),
        "gold": make_ao_material("Mat_Gold_Star", (238, 194, 78), shadow_rgb255=(192, 144, 44), roughness=0.34, specular=0.45, metallic=0.50, rim_strength=0.18),
        "outfit": make_ao_material("Mat_Outfit_Dark", (58, 50, 72), shadow_rgb255=(34, 28, 46), ao_dist=0.11, ao_strength=0.70, roughness=0.86, specular=0.08, rim_strength=0.14),
        "white_trim": make_ao_material("Mat_White_Trim", (246, 243, 255), shadow_rgb255=(198, 190, 224), ao_dist=0.08, ao_strength=0.60, roughness=0.82, specular=0.08, rim_strength=0.12),
        "glove": make_ao_material("Mat_Gloves", (44, 38, 54), shadow_rgb255=(24, 20, 34), ao_dist=0.05, ao_strength=0.50, roughness=0.86, specular=0.08, rim_strength=0.13),
        "tights": make_ao_material("Mat_Tights", (80, 68, 94), shadow_rgb255=(50, 42, 64), ao_dist=0.08, ao_strength=0.58, roughness=0.84, specular=0.10, rim_strength=0.13),
        "boot_white": make_ao_material("Mat_Boot_White", (246, 243, 255), shadow_rgb255=(196, 188, 222), ao_dist=0.09, ao_strength=0.66, roughness=0.80, specular=0.10, rim_strength=0.12),
        "boot_sole": make_ao_material("Mat_Boot_Sole", (42, 36, 52), shadow_rgb255=(22, 18, 32), ao_dist=0.06, ao_strength=0.50, roughness=0.86, specular=0.10, rim_strength=0.10),
        "fx_pink": make_ao_material("Mat_FX_Pink", (246, 170, 194), roughness=0.5, emission_strength=0.45),
        "fx_red": make_ao_material("Mat_FX_Red", (238, 72, 90), roughness=0.5, emission_strength=0.45),
        "fx_white": make_ao_material("Mat_FX_White", (248, 248, 254), roughness=0.4, emission_strength=0.55),
        "fx_blue": make_ao_material("Mat_FX_Blue", (176, 206, 248), roughness=0.4, emission_strength=0.45),
    }


def create_mesh_obj(name, bm, mat, col, smooth=False):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.00015)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    for poly in mesh.polygons:
        poly.use_smooth = smooth

    mesh.validate(verbose=False)

    obj = bpy.data.objects.new(name, mesh)
    if mat is not None:
        if isinstance(mat, (list, tuple)):
            for m in mat:
                obj.data.materials.append(m)
        else:
            obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def build_loft_rings(bm, rings, closed_bottom=False, closed_top=False, mat_index=0):
    n = len(rings[0])
    vert_rings = [[bm.verts.new(Vector(p)) for p in ring] for ring in rings]

    for r in range(len(vert_rings) - 1):
        r0, r1 = vert_rings[r], vert_rings[r + 1]
        for i in range(n):
            ni = (i + 1) % n
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            f.material_index = mat_index

    if closed_bottom:
        c = bm.verts.new(sum((v.co for v in vert_rings[0]), Vector()) / n)
        for i in range(n):
            ni = (i + 1) % n
            f = bm.faces.new((c, vert_rings[0][ni], vert_rings[0][i]))
            f.material_index = mat_index

    if closed_top:
        c = bm.verts.new(sum((v.co for v in vert_rings[-1]), Vector()) / n)
        for i in range(n):
            ni = (i + 1) % n
            f = bm.faces.new((vert_rings[-1][i], vert_rings[-1][ni], c))
            f.material_index = mat_index

    return vert_rings


def box_ring(cx, cy, cz, rx, ry, chamfer=0.22):
    """
    Create an 8-point chamfered-rectangle ring (flat front, flat back, flat sides, crisp 45° corners).
    Ordered CCW starting from front-left so face normals match build_loft_rings!
    """
    c = max(0.02, min(0.45, chamfer))
    ix = rx * (1.0 - c)
    iy = ry * (1.0 - c)
    return [
        (cx - ix, cy - ry, cz),  # front-left
        (cx + ix, cy - ry, cz),  # front-right
        (cx + rx, cy - iy, cz),  # right-front
        (cx + rx, cy + iy, cz),  # right-back
        (cx + ix, cy + ry, cz),  # back-right
        (cx - ix, cy + ry, cz),  # back-left
        (cx - rx, cy + iy, cz),  # left-back
        (cx - rx, cy - iy, cz),  # left-front
    ]


def box_ring_x(cx, cy, cz, ry, rz, chamfer=0.22):
    """8-point chamfered-rectangle ring in YZ plane for horizontal sleeves/hands along X."""
    c = max(0.02, min(0.45, chamfer))
    iy = ry * (1.0 - c)
    iz = rz * (1.0 - c)
    return [
        (cx, cy + iy, cz - rz),
        (cx, cy + ry, cz - iz),
        (cx, cy + ry, cz + iz),
        (cx, cy + iy, cz + rz),
        (cx, cy - iy, cz + rz),
        (cx, cy - ry, cz + iz),
        (cx, cy - ry, cz - iz),
        (cx, cy - iy, cz - rz),
    ]


def add_tube_segment(bm, p0, p1, radius, mat_idx=0, segs=4):
    """Blocky 4-sided low-poly cord/strap segment."""
    v0, v1 = Vector(p0), Vector(p1)
    tang = v1 - v0
    if tang.length < 1e-5:
        return
    tang.normalize()
    up = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
    side = tang.cross(up).normalized()
    norm = side.cross(tang).normalized()
    r_start, r_end = [], []
    for k in range(segs):
        ang = 2.0 * math.pi * k / segs + math.pi / 4.0
        off = side * (radius * math.cos(ang)) + norm * (radius * math.sin(ang))
        r_start.append(bm.verts.new(v0 + off))
        r_end.append(bm.verts.new(v1 + off))
    for k in range(segs):
        nk = (k + 1) % segs
        bm.faces.new((r_start[k], r_start[nk], r_end[nk], r_end[k])).material_index = mat_idx
    c0 = bm.verts.new(v0)
    c1 = bm.verts.new(v1)
    for k in range(segs):
        nk = (k + 1) % segs
        bm.faces.new((c0, r_start[nk], r_start[k])).material_index = mat_idx
        bm.faces.new((r_end[k], r_end[nk], c1)).material_index = mat_idx


def build_head(mats, col):
    bm = bmesh.new()
    # Clean 2D planar square-chibi head: unbroken flat front face canvas (Z=1.186..1.388, zero horizontal seams across eyes/cheeks!)
    # Tuck forehead dome cleanly inside front bangs so ZERO pink head corners poke through near hairclip!
    specs = [
        (1.158, -0.012, 0.072, 0.056, 0.14),
        (1.170, -0.012, 0.106, 0.080, 0.12),
        (1.186, -0.012, 0.124, 0.092, 0.10),
        (1.374,  0.002, 0.106, 0.080, 0.12),
        (1.412,  0.006, 0.080, 0.066, 0.12),
        (1.428,  0.008, 0.052, 0.046, 0.12),
    ]
    rings = []
    for (z, cy, rx, ry, ch) in specs:
        pts = box_ring(0.0, cy, z, rx, ry, chamfer=ch)
        if z < 1.192:
            pts = [(x, y, vz + 0.005 * min(1.0, abs(x) / 0.112)) for (x, y, vz) in pts]
        rings.append(pts)
    build_loft_rings(bm, rings, closed_bottom=True, closed_top=True)

    uv_layer = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        center = face.calc_center_median()
        is_front = (center.y < -0.054 and abs(center.x) < 0.140 and 1.152 <= center.z <= 1.402)
        for loop in face.loops:
            if is_front:
                co = loop.vert.co
                # Wider planar UV framing (0.228m x 0.222m) so WuWa eyes & blush fill the 2D face cleanly
                u_loc = max(0.02, min(0.98, 0.5 + co.x / 0.228))
                v_loc = max(0.02, min(0.98, (co.z - 1.148) / 0.222))
                loop[uv_layer].uv = (0.25 * u_loc, 0.50 + 0.50 * v_loc)
            else:
                loop[uv_layer].uv = (0.01, 0.98)

    return create_mesh_obj("Geo_Head", bm, mats["face"], col, smooth=False)


def build_body_skin(mats, col):
    bm = bmesh.new()
    # Compact upper-chest/collarbone & snug neck matching Ref head-to-shoulder proportion
    specs = [
        (0.980, 0.004, 0.114, 0.046, 0.30),
        (1.030, 0.005, 0.132, 0.048, 0.30),
        (1.072, 0.005, 0.140, 0.050, 0.30),
        (1.102, 0.006, 0.108, 0.046, 0.30),
        (1.124, 0.007, 0.052, 0.039, 0.28),
        (1.142, 0.008, 0.043, 0.036, 0.28),
        (1.162, 0.008, 0.042, 0.035, 0.28),
        (1.180, 0.004, 0.044, 0.036, 0.28),
    ]
    rings = [box_ring(0.0, cy, z, rx, ry, chamfer=ch) for (z, cy, rx, ry, ch) in specs]
    build_loft_rings(bm, rings, closed_bottom=True, closed_top=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj("Geo_Body_Skin", bm, mats["skin"], col, smooth=True)


def build_choker_and_pendant(mats, col):
    bm = bmesh.new()
    # Snug compact choker tucked high below chin (Z=1.130..1.154)
    specs = [
        (1.128, 0.008, 0.045, 0.0385, 0.28),
        (1.130, 0.008, 0.048, 0.0415, 0.28),
        (1.154, 0.008, 0.048, 0.0415, 0.28),
        (1.156, 0.008, 0.045, 0.0385, 0.28),
    ]
    rings = [box_ring(0.0, cy, z, rx, ry, chamfer=ch) for (z, cy, rx, ry, ch) in specs]
    build_loft_rings(bm, rings, closed_bottom=False, closed_top=False, mat_index=0)

    # Tiny front clasp ring
    m_ring = Matrix.Translation((0.0, -0.045, 1.127)) @ Matrix.Diagonal((0.0042, 0.0032, 0.0042, 1.0))
    bmesh.ops.create_cube(bm, size=2.0, matrix=m_ring)

    def add_star(scale_xy, depth_y, y_center, mat_idx, in_scale=1.0):
        # Clean diamond 4-point star pendant tucked above lowered off-shoulder neckline
        cx, cz = 0.0, 1.106
        pts_2d = []
        r_out_x, r_out_z = 0.0175 * scale_xy, 0.0185 * scale_xy
        r_in = 0.0060 * scale_xy * in_scale
        for i in range(8):
            ang = i * math.pi / 4.0
            rx, rz = (r_out_x, r_out_z) if i % 2 == 0 else (r_in, r_in)
            pts_2d.append((cx + rx * math.sin(ang), cz + rz * math.cos(ang)))
        def tilt_y(pz):
            return y_center - (1.126 - pz) * 0.24

        front_verts = [bm.verts.new((px, tilt_y(pz) - depth_y * 0.5, pz)) for (px, pz) in pts_2d]
        back_verts = [bm.verts.new((px, tilt_y(pz) + depth_y * 0.5, pz)) for (px, pz) in pts_2d]
        bm.faces.new(front_verts).material_index = mat_idx
        bm.faces.new(list(reversed(back_verts))).material_index = mat_idx
        n = len(pts_2d)
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((front_verts[i], back_verts[i], back_verts[ni], front_verts[ni])).material_index = mat_idx

    add_star(1.36, 0.0044, -0.0520, 0, in_scale=1.18)
    add_star(0.90, 0.0062, -0.0530, 1, in_scale=0.95)

    return create_mesh_obj("Geo_Choker_Pendant", bm, [mats["accent"], mats["gold"]], col, smooth=False)


def add_boxy_hair_slab(bm, path_pts, widths, thicknesses, taper_tip=0.24, out_bias=0.68):
    """Flat-front & flat-back 2D rectilinear hair card (eliminates diamond zebra ridges; crisp 2D boxy corners!)."""
    m = len(path_pts)
    rings = []
    tip_side = Vector((1.0, 0.0, 0.0))
    tip_norm = Vector((0.0, -1.0, 0.0))
    for i in range(m - 1):
        p = Vector(path_pts[i])
        p_next = Vector(path_pts[i + 1])
        tangent = (p_next - p).normalized()
        outward = Vector((p.x, p.y, (p.z - 1.35) * 0.22))
        if outward.length < 1e-4:
            outward = Vector((0.0, -1.0, 0.0))
        outward.normalize()
        side = tangent.cross(outward)
        if side.length < 1e-4:
            side = Vector((1.0, 0.0, 0.0))
        side.normalize()
        normal = side.cross(tangent).normalized()
        tip_side, tip_norm = side, normal

        w = widths[i] * 0.5
        t_out = thicknesses[i] * out_bias
        t_in = thicknesses[i] * (1.0 - out_bias)

        v_fl = bm.verts.new(p - side * w + normal * t_out)
        v_fr = bm.verts.new(p + side * w + normal * t_out)
        v_br = bm.verts.new(p + side * w - normal * t_in)
        v_bl = bm.verts.new(p - side * w - normal * t_in)
        rings.append([v_fl, v_fr, v_br, v_bl])

    p_end = Vector(path_pts[-1])
    w_tip = widths[-1] * 0.5 * taper_tip
    t_tip_out = max(0.002, thicknesses[-1] * 0.26)
    t_tip_in = max(0.002, thicknesses[-1] * 0.20)
    rings.append([
        bm.verts.new(p_end - tip_side * w_tip + tip_norm * t_tip_out),
        bm.verts.new(p_end + tip_side * w_tip + tip_norm * t_tip_out),
        bm.verts.new(p_end + tip_side * w_tip - tip_norm * t_tip_in),
        bm.verts.new(p_end - tip_side * w_tip - tip_norm * t_tip_in),
    ])

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(4):
            nk = (k + 1) % 4
            bm.faces.new((r0[k], r0[nk], r1[nk], r1[k]))

    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def build_hair(mats, col):
    bm = bmesh.new()

    # 1. Stepped Boxy Flat-Topped 2D Crown Block (clean crisp roofline, zero protruding slab stubs!)
    cap_specs = [
        (1.170, 0.044, 0.168, 0.126, 0.10),
        (1.240, 0.042, 0.180, 0.134, 0.10),
        (1.315, 0.032, 0.174, 0.130, 0.09),
        (1.384, 0.022, 0.150, 0.118, 0.09),
        (1.424, 0.014, 0.130, 0.106, 0.08),
        (1.448, 0.010, 0.114, 0.094, 0.08),
    ]
    cap_rings = []
    for (z, cy, rx, ry, ch) in cap_specs:
        pts = box_ring(0.0, cy, z, rx, ry, chamfer=ch)
        fixed = []
        for (x, y, vz) in pts:
            if y < -0.028 and vz < 1.404:
                y = -0.028 - max(0.0, (vz - 1.170) * 0.18)
            fixed.append((x, y, vz))
        cap_rings.append(fixed)
    build_loft_rings(bm, cap_rings, closed_bottom=True, closed_top=True)

    # 2. Broad Overlapping Flat 2D Anime Bangs tucked neatly INSIDE top crown roof (zero top shark fins!)
    add_boxy_hair_slab(
        bm,
        [(0.004, -0.056, 1.412), (0.005, -0.112, 1.354), (0.006, -0.114, 1.300), (0.000, -0.110, 1.252)],
        [0.126, 0.088, 0.044], [0.013, 0.011, 0.007], taper_tip=0.16
    )
    add_boxy_hair_slab(
        bm,
        [(-0.028, -0.054, 1.410), (-0.026, -0.110, 1.352), (-0.022, -0.110, 1.302), (-0.018, -0.107, 1.266)],
        [0.108, 0.074, 0.036], [0.013, 0.011, 0.007], taper_tip=0.18
    )
    for s in (-1.0, 1.0):
        # Wide overlapping inner brow bangs forming continuous clean hair curtain across brow
        add_boxy_hair_slab(
            bm,
            [(s * 0.046, -0.054, 1.410), (s * 0.052, -0.111, 1.354), (s * 0.056, -0.110, 1.306), (s * 0.058, -0.106, 1.268)],
            [0.122, 0.088, 0.048], [0.013, 0.011, 0.007], taper_tip=0.20
        )
        # Wide boxy outer temple slabs sealing top-outer corners seamlessly inside cap roof
        add_boxy_hair_slab(
            bm,
            [(s * 0.080, -0.050, 1.408), (s * 0.094, -0.104, 1.346), (s * 0.102, -0.102, 1.292), (s * 0.104, -0.097, 1.250)],
            [0.118, 0.086, 0.050], [0.014, 0.012, 0.008], taper_tip=0.26
        )
        # Wide square-chisel cheek curtains framing outer cheeks & jawline down to Z=1.128!
        add_boxy_hair_slab(
            bm,
            [(s * 0.102, -0.038, 1.404), (s * 0.124, -0.094, 1.324), (s * 0.130, -0.090, 1.242), (s * 0.124, -0.082, 1.132)],
            [0.106, 0.084, 0.058], [0.016, 0.014, 0.009], taper_tip=0.40
        )
        add_boxy_hair_slab(
            bm,
            [
                (s * 0.104, -0.018, 1.414),
                (s * 0.138, -0.078, 1.312),
                (s * 0.152, -0.072, 1.220),
                (s * 0.144, -0.064, 1.164),
                (s * 0.126, -0.052, 1.124),
            ],
            [0.104, 0.092, 0.076, 0.052], [0.022, 0.018, 0.015, 0.010], taper_tip=0.42
        )
        # Boxy chiseled bottom-cheek lock cupping cheek blush edge cleanly
        add_boxy_hair_slab(
            bm,
            [
                (s * 0.114, -0.024, 1.292),
                (s * 0.142, -0.054, 1.216),
                (s * 0.130, -0.056, 1.160),
                (s * 0.112, -0.050, 1.122),
            ],
            [0.068, 0.058, 0.042], [0.017, 0.013, 0.009], taper_tip=0.46
        )

    # 3. Bold Boxy-2D Flared A-Frame Side Wing Clumps (chunky flat anime spikes!)
    for s in (-1.0, 1.0):
        add_boxy_hair_slab(
            bm,
            [
                (s * 0.096, -0.012, 1.388),
                (s * 0.160, -0.006, 1.308),
                (s * 0.198, -0.002, 1.260),
                (s * 0.214,  0.004, 1.236),
            ],
            [0.098, 0.084, 0.054], [0.024, 0.020, 0.012], taper_tip=0.20
        )
        add_boxy_hair_slab(
            bm,
            [
                (s * 0.112,  0.008, 1.344),
                (s * 0.180,  0.012, 1.254),
                (s * 0.214,  0.016, 1.202),
                (s * 0.228,  0.018, 1.176),
            ],
            [0.108, 0.092, 0.058], [0.026, 0.022, 0.013], taper_tip=0.20
        )
        add_boxy_hair_slab(
            bm,
            [
                (s * 0.116,  0.026, 1.298),
                (s * 0.170,  0.030, 1.210),
                (s * 0.194,  0.032, 1.154),
                (s * 0.200,  0.030, 1.116),
            ],
            [0.108, 0.090, 0.058], [0.026, 0.020, 0.013], taper_tip=0.24
        )

    # 4. Smoothly Tucked Layered Boxy Back Bob Plates (seamless crown roots tucked below Z=1.402!)
    add_boxy_hair_slab(
        bm,
        [(0.0, 0.054, 1.400), (0.0, 0.128, 1.340), (0.0, 0.164, 1.262), (0.0, 0.162, 1.174)],
        [0.158, 0.146, 0.092], [0.032, 0.028, 0.018], taper_tip=0.26
    )
    for idx, deg in enumerate([-96, -68, -40, -16, 16, 40, 68, 96]):
        a = math.radians(deg)
        sx, sy = math.sin(a), math.cos(a)
        y_bias = 0.022 + 0.012 * max(0.0, sy)
        flare = 0.162 + 0.010 * (1.0 - abs(deg) / 100.0)
        tip_z = 1.218 + (0.022 if idx % 2 == 0 else -0.016)
        add_boxy_hair_slab(
            bm,
            [
                (sx * 0.088, sy * 0.076 + 0.014, 1.398),
                (sx * 0.138, sy * 0.120 + y_bias, 1.334),
                (sx * 0.164, sy * 0.146 + y_bias, 1.266),
                (sx * (flare + 0.018 * abs(sx)), sy * flare + y_bias * 1.05, tip_z),
            ],
            [0.124, 0.102, 0.058], [0.024, 0.020, 0.013], taper_tip=0.22
        )

    lower_specs = [
        (-112, 1.116, 0.184), (-84, 1.110, 0.178), (-54, 1.124, 0.166), (-26, 1.148, 0.156),
        (0,    1.132, 0.158),
        (26,   1.148, 0.156), (54,  1.124, 0.166), (84,  1.110, 0.178), (112, 1.116, 0.184),
    ]
    for deg, tip_z, flare in lower_specs:
        a = math.radians(deg)
        sx, sy = math.sin(a), math.cos(a)
        y_bias = 0.020 + 0.010 * max(0.0, sy)
        add_boxy_hair_slab(
            bm,
            [
                (sx * 0.108, sy * 0.094 + y_bias * 0.7, 1.324),
                (sx * 0.146, sy * 0.124 + y_bias, 1.246),
                (sx * 0.166, sy * 0.140 + y_bias, 1.186),
                (sx * flare, sy * (flare * 0.88) + y_bias * 0.9, tip_z),
            ],
            [0.110, 0.090, 0.052], [0.024, 0.020, 0.012], taper_tip=0.24
        )

    # 5. Crisp Flat-Ribbon Crescent Ahoge atop Z=1.448 crown
    add_boxy_hair_slab(
        bm,
        [
            ( 0.004, 0.012, 1.446),
            (-0.018, 0.010, 1.474),
            (-0.028, 0.008, 1.494),
            (-0.002, 0.008, 1.504),
            ( 0.026, 0.008, 1.492),
        ],
        [0.036, 0.034, 0.024, 0.012], [0.012, 0.010, 0.008, 0.005], taper_tip=0.18
    )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj("Geo_Hair", bm, mats["hair"], col, smooth=False)


def build_puppy_ears(mats, col):
    bm = bmesh.new()
    # Boxy angular trapezoidal puppy ear flaps hanging mid-back crown matching Ref side_l / side_r!
    for s in (-1.0, 1.0):
        spine = [
            (s * 0.104,  0.018, 1.418),
            (s * 0.160,  0.038, 1.384),
            (s * 0.210,  0.062, 1.338),
            (s * 0.238,  0.080, 1.300),
            (s * 0.222,  0.086, 1.284),
        ]
        radii = [
            (0.022, 0.028),
            (0.036, 0.040),
            (0.046, 0.046),
            (0.042, 0.044),
            (0.026, 0.026),
        ]
        rings = []
        c = 0.07
        for idx, (pt, (rx, ry)) in enumerate(zip(spine, radii)):
            p = Vector(pt)
            p_next = Vector(spine[min(idx + 1, len(spine) - 1)])
            p_prev = Vector(spine[max(idx - 1, 0)])
            tang = (p_next - p_prev).normalized()
            fwd = Vector((0.0, -1.0, 0.0))
            side = tang.cross(fwd).normalized()
            up_n = side.cross(tang).normalized()
            ix, iy = rx * (1.0 - c), ry * (1.0 - c)
            local_pts = [
                (-ix, -ry), (ix, -ry), (rx, -iy), (rx, iy),
                (ix, ry), (-ix, ry), (-rx, iy), (-rx, -iy),
            ]
            ring = [p + side * lx + up_n * ly for (lx, ly) in local_pts]
            rings.append(ring)
        build_loft_rings(bm, rings, closed_bottom=True, closed_top=True)

    return create_mesh_obj("Geo_PuppyEars", bm, mats["ear"], col, smooth=False)


def build_hairclip(mats, col):
    bm = bmesh.new()
    # Two sharp miniature X crosses angled down-right above left temple
    center = Vector((0.096, -0.092, 1.404))
    n_dir = Vector((0.52, -0.74, 0.42)).normalized()
    u_dir = Vector((0.0, 0.0, 1.0)).cross(n_dir).normalized()
    v_dir = n_dir.cross(u_dir).normalized()

    spine_ang = math.radians(-28.0)
    s_u = u_dir * math.cos(spine_ang) + v_dir * math.sin(spine_ang)
    s_v = -u_dir * math.sin(spine_ang) + v_dir * math.cos(spine_ang)

    bars = [
        (0.0,   0.000, 0.021, 0.0019),
        (50.0,  0.009, 0.011, 0.0019),
        (-50.0, 0.009, 0.011, 0.0019),
        (50.0, -0.009, 0.011, 0.0019),
        (-50.0,-0.009, 0.011, 0.0019),
    ]
    for ang_deg, off_s, L, W in bars:
        a = math.radians(ang_deg)
        axis_a = s_u * math.cos(a) + s_v * math.sin(a)
        axis_b = -s_u * math.sin(a) + s_v * math.cos(a)
        c_pos = center + s_u * off_s
        T = 0.0038
        mat_local = Matrix((
            (axis_a.x * L, axis_b.x * W, n_dir.x * T, c_pos.x),
            (axis_a.y * L, axis_b.y * W, n_dir.y * T, c_pos.y),
            (axis_a.z * L, axis_b.z * W, n_dir.z * T, c_pos.z),
            (0.0,          0.0,          0.0,         1.0),
        ))
        bmesh.ops.create_cube(bm, size=2.0, matrix=mat_local)

    return create_mesh_obj("Geo_Hairclip", bm, mats["accent"], col, smooth=False)


def build_outfit_top(mats, col):
    bm = bmesh.new()

    # 1. Boxier Low-Poly Angular Tunic Dress (less extreme waist pinch -> wider chest & boxy skirt tiers)
    n_arc = 24
    p_tunic = 0.54

    def tunic_point(ang, z, cy, rx, ry_f, ry_b, fold_amp=0.0):
        ca, sa = math.cos(ang), math.sin(ang)
        sx = math.copysign(abs(ca) ** p_tunic, ca)
        sy = math.copysign(abs(sa) ** p_tunic, sa)
        ry = ry_b if sy >= 0.0 else ry_f
        radial_mod = 1.0 + fold_amp * math.cos(6.0 * (ang + math.pi * 0.5))
        x = rx * sx * radial_mod
        y = cy + ry * sy * radial_mod
        vz = z
        if z > 1.030:
            u_x = abs(sx)
            if sa < 0.0:
                vz -= 0.034 * ((-sa) ** 1.15) * (1.0 - 0.78 * (u_x ** 1.3))
            elif sa > 0.0:
                vz -= 0.056 * (sa ** 1.05) * (1.0 - 0.78 * (u_x ** 1.5))
        return x, y, vz

    upper_specs = [
        (1.068, 0.004, 0.140, 0.058, 0.058, 0.000),
        (1.028, 0.004, 0.138, 0.074, 0.068, 0.000),
        (0.986, 0.002, 0.128, 0.082, 0.072, 0.000),
        (0.930, 0.002, 0.118, 0.076, 0.072, 0.000),
        (0.878, 0.003, 0.114, 0.074, 0.072, 0.000),
        (0.836, 0.004, 0.140, 0.090, 0.090, 0.005),
        (0.794, 0.004, 0.166, 0.110, 0.110, 0.011),  # fuller tunic flare
    ]
    upper_rings = []
    for (z, cy, rx, ry_f, ry_b, famp) in upper_specs:
        ring_pts = []
        for i in range(n_arc):
            ang = -math.pi * 0.5 + 2.0 * math.pi * i / n_arc
            ring_pts.append(tunic_point(ang, z, cy, rx, ry_f, ry_b, famp))
        upper_rings.append(ring_pts)
    build_loft_rings(bm, upper_rings, closed_bottom=False, closed_top=True, mat_index=0)

    slit_specs = [
        (0.794, 0.004, 0.166, 0.110, 0.110, 0.011, 0.0000),
        (0.768, 0.004, 0.178, 0.120, 0.122, 0.015, 0.0065),
        (0.744, 0.004, 0.188, 0.128, 0.130, 0.018, 0.0120),
        (0.720, 0.004, 0.196, 0.136, 0.138, 0.020, 0.0160),
    ]
    s_outer, s_inner = [], []
    apex_pts = [upper_rings[-1][i % n_arc] for i in range(n_arc + 1)]
    for idx, (z, cy, rx, ry_f, ry_b, famp, slit_x) in enumerate(slit_specs):
        row_o, row_i = [], []
        if idx == 0:
            pts = apex_pts
        else:
            ca_t = min(0.95, max(0.0, slit_x / rx) ** (1.0 / p_tunic))
            d_ang = math.asin(ca_t)
            a_start = -math.pi * 0.5 + d_ang
            a_end = 1.5 * math.pi - d_ang
            pts = []
            for i in range(n_arc + 1):
                ang = a_start + (i / n_arc) * (a_end - a_start)
                pts.append(tunic_point(ang, z, cy, rx, ry_f, ry_b, famp))
        for (px, py, pz) in pts:
            row_o.append(bm.verts.new(Vector((px, py, pz))))
            row_i.append(bm.verts.new(Vector((px * 0.948, py * 0.948 + 0.001, pz + 0.003))))
        s_outer.append(row_o)
        s_inner.append(row_i)

    for r in range(len(s_outer) - 1):
        for i in range(n_arc):
            bm.faces.new((s_outer[r][i], s_outer[r][i + 1], s_outer[r + 1][i + 1], s_outer[r + 1][i])).material_index = 0
            bm.faces.new((s_inner[r][i], s_inner[r + 1][i], s_inner[r + 1][i + 1], s_inner[r][i + 1])).material_index = 0
    for i in range(n_arc):
        bm.faces.new((s_outer[-1][i], s_outer[-1][i + 1], s_inner[-1][i + 1], s_inner[-1][i])).material_index = 0
        bm.faces.new((s_outer[0][i], s_inner[0][i], s_inner[0][i + 1], s_outer[0][i + 1])).material_index = 0
    for r in range(len(s_outer) - 1):
        bm.faces.new((s_outer[r][0], s_outer[r + 1][0], s_inner[r + 1][0], s_inner[r][0])).material_index = 0
        bm.faces.new((s_outer[r][-1], s_inner[r][-1], s_inner[r + 1][-1], s_outer[r + 1][-1])).material_index = 0

    # 2. Crisp Squared-Off Off-Shoulder Sailor Collar + Continuous White Piping Stripe
    n_col = 32

    def collar_ring_pts(u, radial_bias=0.0):
        pts = []
        for i in range(n_col):
            th = -math.pi * 0.5 + 2.0 * math.pi * i / n_col
            ca, sa = math.cos(th), math.sin(th)
            sx = math.copysign(abs(ca) ** 0.55, ca)
            sy = math.copysign(abs(sa) ** 0.55, sa)
            u_x = abs(sx)
            w_back = 0.5 * (1.0 + sa)

            # Angular V-sailor collar wrapping cleanly OVER shoulder sleeve roots (never buried by sleeves!)
            rx = (0.156 + 0.074 * (u ** 0.90)) + radial_bias
            ry_f = (0.062 + 0.048 * (u ** 0.88)) + radial_bias
            ry_b = (0.058 + 0.042 * (u ** 0.88)) + radial_bias
            ry = ry_b if sy >= 0.0 else ry_f

            z_front_curve = 1.088 - 0.040 * (1.0 - (u_x ** 0.92))
            z_back_curve  = 1.088 - 0.056 * (1.0 - (u_x ** 1.45))
            z_top = z_front_curve * (1.0 - w_back) + z_back_curve * w_back

            drop_front = 0.052 + 0.008 * (1.0 - u_x)
            drop_back  = 0.052
            drop = drop_front * (1.0 - w_back) + drop_back * w_back
            shoulder_tuck = 0.004 * (u_x ** 2.2) * (u ** 1.1)
            vz = z_top - drop * u - shoulder_tuck
            pts.append((rx * sx, 0.004 + ry * sy, vz))
        return pts

    c_uv = [
        (0.00, 0.0000, 0),
        (0.77, 0.0010, 0),
        (0.85, 0.0022, 1),  # unbroken white border wrapping cleanly across front V, shoulders & back V!
        (0.92, 0.0018, 0),
        (1.00, 0.0000, 0),
    ]
    v_out = [[bm.verts.new(Vector(p)) for p in collar_ring_pts(u, rb)] for (u, rb, _) in c_uv]
    for r in range(len(v_out) - 1):
        mat_idx = c_uv[r][2]
        for i in range(n_col):
            ni = (i + 1) % n_col
            bm.faces.new((v_out[r][i], v_out[r][ni], v_out[r + 1][ni], v_out[r + 1][i])).material_index = mat_idx

    c_in_top = collar_ring_pts(0.00, radial_bias=-0.004)
    c_in_bot = collar_ring_pts(1.00, radial_bias=-0.004)
    v_in_top = [bm.verts.new(Vector((p[0], p[1], p[2] - 0.003))) for p in c_in_top]
    v_in_bot = [bm.verts.new(Vector((p[0], p[1], p[2] - 0.003))) for p in c_in_bot]
    for i in range(n_col):
        ni = (i + 1) % n_col
        bm.faces.new((v_in_top[i], v_in_top[ni], v_out[0][ni], v_out[0][i])).material_index = 0
        bm.faces.new((v_in_bot[i], v_in_bot[ni], v_in_top[ni], v_in_top[i])).material_index = 0
        bm.faces.new((v_out[-1][i], v_out[-1][ni], v_in_bot[ni], v_in_bot[i])).material_index = 0

    # 3. Squared-Off Puffed Bishop Sleeves (gentle natural gravity drape + crisp 2D angular corners!)
    for s in (-1.0, 1.0):
        sleeve_stations = [
            (0.126, 0.996, 0.004, 0.036, 0.034, 0.14, 0),
            (0.176, 0.991, 0.004, 0.042, 0.038, 0.14, 0),
            (0.228, 0.986, 0.005, 0.049, 0.045, 0.14, 0),
            (0.284, 0.980, 0.006, 0.064, 0.068, 0.15, 0),
            (0.336, 0.978, 0.007, 0.066, 0.072, 0.15, 0),
            (0.372, 0.984, 0.005, 0.052, 0.058, 0.14, 0),
            (0.382, 0.986, 0.004, 0.038, 0.040, 0.12, 0),
            (0.388, 0.986, 0.003, 0.040, 0.042, 0.11, 0),
            (0.398, 0.986, 0.003, 0.034, 0.034, 0.11, 1),  # purely radial white cuff band!
            (0.404, 0.986, 0.002, 0.034, 0.034, 0.11, 0),
            (0.408, 0.986, 0.002, 0.025, 0.025, 0.11, 0),
        ]
        s_rings = []
        for (xd, zc, yc, ry, rz, ch, _) in sleeve_stations:
            pts = box_ring_x(s * xd, yc, zc, ry, rz, chamfer=ch)
            s_rings.append([bm.verts.new(Vector(p)) for p in pts])

        n_s = 8
        for r in range(len(s_rings) - 1):
            mat_idx = sleeve_stations[r][6]
            r0, r1 = s_rings[r], s_rings[r + 1]
            for k in range(n_s):
                nk = (k + 1) % n_s
                verts = (r0[k], r0[nk], r1[nk], r1[k]) if s > 0 else (r0[k], r1[k], r1[nk], r0[nk])
                bm.faces.new(verts).material_index = mat_idx

        c_end = bm.verts.new(Vector((s * 0.408, 0.002, 0.986)))
        rl = s_rings[-1]
        for k in range(n_s):
            nk = (k + 1) % n_s
            verts = (rl[k], rl[nk], c_end) if s > 0 else (rl[nk], rl[k], c_end)
            bm.faces.new(verts).material_index = 0

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj("Geo_Outfit_Top", bm, [mats["outfit"], mats["white_trim"]], col, smooth=False)


def build_chest_bow(mats, col):
    bm = bmesh.new()
    # Fuller puffed rounded-top white bow tucked snugly right up at center collar V matching Ref!
    knot_mat = Matrix.Translation((0.0, -0.105, 1.034)) @ Matrix.Diagonal((0.015, 0.010, 0.013, 1.0))
    bmesh.ops.create_cube(bm, size=2.0, matrix=knot_mat)

    for s in (-1.0, 1.0):
        stations = [
            (0.011, -0.105, 1.034, 0.007, 0.011),
            (0.042, -0.111, 1.034, 0.011, 0.024),
            (0.072, -0.105, 1.031, 0.011, 0.026),
            (0.088, -0.098, 1.027, 0.007, 0.022),
        ]
        vr = []
        for (xd, yc, zc, ry, rz) in stations:
            z_top = 1.044 + rz * 0.45
            z_bot = zc - rz * 1.12
            z_mid = 0.5 * (z_top + z_bot)
            pts = [
                (s * xd, yc - ry * 0.85, z_bot),
                (s * xd, yc + ry * 0.85, z_bot),
                (s * xd, yc + ry,        z_mid),
                (s * xd, yc + ry * 0.85, z_top),
                (s * xd, yc - ry * 0.85, z_top),
                (s * xd, yc - ry,        z_mid),
            ]
            vr.append([bm.verts.new(Vector(p)) for p in pts])
        n_loop = 6
        for i in range(len(vr) - 1):
            r0, r1 = vr[i], vr[i + 1]
            for k in range(n_loop):
                nk = (k + 1) % n_loop
                bm.faces.new((r0[k], r0[nk], r1[nk], r1[k]) if s > 0 else (r0[k], r1[k], r1[nk], r0[nk]))
        c_end = bm.verts.new(Vector((s * 0.088, -0.098, 1.026)))
        rl = vr[-1]
        for k in range(n_loop):
            nk = (k + 1) % n_loop
            bm.faces.new((rl[k], rl[nk], c_end) if s > 0 else (rl[nk], rl[k], c_end))

        # Chunkier fuller splayed ribbon tails
        tail_pts = [
            (0.014, -0.103, 1.024, 0.012, 0.0045),
            (0.028, -0.106, 0.976, 0.018, 0.0045),
            (0.040, -0.095, 0.926, 0.022, 0.0040),
        ]
        tr = []
        for idx, (xd, yc, zc, w, t) in enumerate(tail_pts):
            x_c = s * xd
            dz_in = -0.004 if idx == len(tail_pts) - 1 else 0.0
            dz_out = 0.002 if idx == len(tail_pts) - 1 else 0.0
            pts = [
                (x_c - s * w, yc - t, zc + dz_in),
                (x_c + s * w, yc - t, zc + dz_out),
                (x_c + s * w, yc + t, zc + dz_out),
                (x_c - s * w, yc + t, zc + dz_in),
            ] if s > 0 else [
                (x_c + s * w, yc - t, zc + dz_out),
                (x_c - s * w, yc - t, zc + dz_in),
                (x_c - s * w, yc + t, zc + dz_in),
                (x_c + s * w, yc + t, zc + dz_out),
            ]
            tr.append([bm.verts.new(Vector(p)) for p in pts])
        for i in range(len(tr) - 1):
            r0, r1 = tr[i], tr[i + 1]
            for k in range(4):
                nk = (k + 1) % 4
                bm.faces.new((r0[k], r0[nk], r1[nk], r1[k]))
        bm.faces.new((tr[-1][3], tr[-1][2], tr[-1][1], tr[-1][0]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj("Geo_Chest_Bow", bm, mats["white_trim"], col, smooth=False)


def build_gloved_hands(mats, col):
    bm = bmesh.new()
    for s in (-1.0, 1.0):
        stations = [
            (0.410, 0.002, 0.986, 0.021, 0.015, 0.16),
            (0.432, 0.001, 0.986, 0.024, 0.017, 0.16),
            (0.458, 0.000, 0.985, 0.024, 0.016, 0.16),
            (0.480, 0.000, 0.984, 0.018, 0.012, 0.16),
            (0.494, 0.000, 0.984, 0.010, 0.007, 0.16),
        ]
        vr = []
        for (xd, yc, zc, ry, rz, ch) in stations:
            pts = box_ring_x(s * xd, yc, zc, ry, rz, chamfer=ch)
            vr.append([bm.verts.new(Vector(p)) for p in pts])
        n = 8
        for i in range(len(vr) - 1):
            r0, r1 = vr[i], vr[i + 1]
            for k in range(n):
                nk = (k + 1) % n
                bm.faces.new((r0[k], r0[nk], r1[nk], r1[k]) if s > 0 else (r0[k], r1[k], r1[nk], r0[nk]))
        c_tip = bm.verts.new(Vector((s * 0.500, 0.000, 0.984)))
        rl = vr[-1]
        for k in range(n):
            nk = (k + 1) % n
            bm.faces.new((rl[k], rl[nk], c_tip) if s > 0 else (rl[nk], rl[k], c_tip))

        add_tube_segment(bm, (s * 0.428, -0.013, 0.988), (s * 0.448, -0.022, 0.997), 0.0072, mat_idx=0, segs=4)
        add_tube_segment(bm, (s * 0.448, -0.022, 0.997), (s * 0.460, -0.025, 1.002), 0.0056, mat_idx=0, segs=4)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj("Geo_Hands", bm, mats["glove"], col, smooth=False)


def build_skirt_and_shorts(mats, col):
    bm = bmesh.new()

    # 1. Chunky Boxy Shorts sticking cleanly below lower pleated tier (Z=0.618)
    pelvis_specs = [
        (0.798, 0.006, 0.120, 0.076, 0.14),
        (0.752, 0.006, 0.138, 0.084, 0.14),
        (0.712, 0.006, 0.140, 0.086, 0.14),
    ]
    p_rings = [box_ring(0.0, cy, z, rx, ry, chamfer=ch) for (z, cy, rx, ry, ch) in pelvis_specs]
    build_loft_rings(bm, p_rings, closed_bottom=True, closed_top=True)

    for s in (-1.0, 1.0):
        leg_specs = [
            (0.732, s * 0.082, 0.004, 0.075, 0.078, 0.13),
            (0.676, s * 0.085, 0.004, 0.076, 0.078, 0.12),
            (0.618, s * 0.088, 0.004, 0.076, 0.077, 0.11),
        ]
        l_rings = [box_ring(cx, cy, z, rx, ry, chamfer=ch) for (z, cx, cy, rx, ry, ch) in leg_specs]
        build_loft_rings(bm, l_rings, closed_bottom=True, closed_top=True)

    # 2. Compact Box-Pleated Lower Skirt Tier extending cleanly over shorts (Z=0.742..0.662)
    n_folds = 10
    n_arc = 36
    p_ruf = 0.52
    lr_specs = [
        (0.742, 0.172, 0.126, 0.0020, 0.011, 0.000),
        (0.718, 0.184, 0.134, 0.0038, 0.016, 0.004),
        (0.694, 0.196, 0.144, 0.0055, 0.020, 0.008),
        (0.674, 0.202, 0.148, 0.0062, 0.024, 0.012),
        (0.662, 0.198, 0.144, 0.0052, 0.027, 0.014),
    ]
    vr_low, vr_low_in = [], []
    for (z_base, rx, ry, amp, slit_x, back_raise) in lr_specs:
        ca_t = min(0.95, max(0.0, slit_x / rx) ** (1.0 / p_ruf))
        d_ang = math.asin(ca_t)
        a_start = -math.pi * 0.5 + d_ang
        a_end = 1.5 * math.pi - d_ang
        row_o, row_i = [], []
        for i in range(n_arc + 1):
            ang = a_start + (i / n_arc) * (a_end - a_start)
            ca, sa = math.cos(ang), math.sin(ang)
            sx = math.copysign(abs(ca) ** p_ruf, ca)
            sy = math.copysign(abs(sa) ** p_ruf, sa)
            wave = 0.70 * math.cos(n_folds * ang) + 0.30 * math.cos(2.0 * n_folds * ang)
            dr = amp * wave
            vz = z_base + (back_raise * (sa ** 1.3) if sa > 0.0 else 0.0)
            px = (rx + dr) * sx
            py = 0.005 + (ry + dr) * sy
            row_o.append(bm.verts.new(Vector((px, py, vz))))
            row_i.append(bm.verts.new(Vector((px * 0.945, py * 0.945, vz + 0.003))))
        vr_low.append(row_o)
        vr_low_in.append(row_i)

    for r in range(len(vr_low) - 1):
        for i in range(n_arc):
            bm.faces.new((vr_low[r][i], vr_low[r][i + 1], vr_low[r + 1][i + 1], vr_low[r + 1][i]))
            bm.faces.new((vr_low_in[r][i], vr_low_in[r + 1][i], vr_low_in[r + 1][i + 1], vr_low_in[r][i + 1]))
    for i in range(n_arc):
        bm.faces.new((vr_low[0][i], vr_low_in[0][i], vr_low_in[0][i + 1], vr_low[0][i + 1]))
        bm.faces.new((vr_low[-1][i], vr_low[-1][i + 1], vr_low_in[-1][i + 1], vr_low_in[-1][i]))
    for r in range(len(vr_low) - 1):
        bm.faces.new((vr_low[r][0], vr_low[r + 1][0], vr_low_in[r + 1][0], vr_low_in[r][0]))
        bm.faces.new((vr_low[r][-1], vr_low_in[r][-1], vr_low_in[r + 1][-1], vr_low[r + 1][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj("Geo_Skirt_Shorts", bm, mats["outfit"], col, smooth=False)


def build_legs_tights(mats, col):
    bm = bmesh.new()
    # Sleek stylized anime low-poly legs: clean shapely S-curve (fixes harsh side-view knee zig-zag!)
    for s in (-1.0, 1.0):
        stations = [
            (0.685, s * 0.080,  0.000, 0.058, 0.064, 0.24),
            (0.600, s * 0.081, -0.002, 0.055, 0.060, 0.24),
            (0.515, s * 0.083, -0.004, 0.044, 0.050, 0.24),
            (0.456, s * 0.086, -0.003, 0.038, 0.044, 0.24),
            (0.406, s * 0.095,  0.006, 0.043, 0.049, 0.24),
            (0.360, s * 0.102,  0.014, 0.044, 0.049, 0.24),
            (0.286, s * 0.109,  0.016, 0.038, 0.041, 0.24),
            (0.228, s * 0.113,  0.016, 0.036, 0.038, 0.24),
            (0.178, s * 0.114,  0.016, 0.035, 0.037, 0.24),
        ]
        rings = [box_ring(cx, cy, z, rx, ry, chamfer=ch) for (z, cx, cy, rx, ry, ch) in stations]
        build_loft_rings(bm, rings, closed_bottom=True, closed_top=True)
    return create_mesh_obj("Geo_Legs_Tights", bm, mats["tights"], col, smooth=False)


def boot_box_ring(cx, y_front, y_back, half_w, z, chamfer=0.08):
    """Squared-off 2D boxy boot footprint (flat front toe, flat sides, flat heel, sharp chamfer corners)."""
    cy = 0.5 * (y_front + y_back)
    ry = 0.5 * (y_back - y_front)
    return box_ring(cx, cy, z, half_w, ry, chamfer=chamfer)


def build_boots(mats, col):
    bm = bmesh.new()
    # Sleek crisp boxy square-toed platform boots + recessed dark tongue strip behind laces (chamfer=0.08!)
    for s in (-1.0, 1.0):
        cx = s * 0.114

        # 1. Square Platform Sole with distinct heel lug step (Z=0.000 .. 0.052)
        fore_rings = [
            boot_box_ring(cx, -0.146, -0.006, 0.064, 0.000, chamfer=0.08),
            boot_box_ring(cx, -0.150, -0.006, 0.067, 0.018, chamfer=0.08),
        ]
        build_loft_rings(bm, fore_rings, closed_bottom=True, closed_top=False, mat_index=1)

        heel_rings = [
            boot_box_ring(cx, 0.028, 0.108, 0.062, 0.000, chamfer=0.08),
            boot_box_ring(cx, 0.026, 0.110, 0.064, 0.018, chamfer=0.08),
        ]
        build_loft_rings(bm, heel_rings, closed_bottom=True, closed_top=False, mat_index=1)

        mid_sole_rings = [
            boot_box_ring(cx, -0.150, 0.110, 0.067, 0.015, chamfer=0.08),
            boot_box_ring(cx, -0.152, 0.112, 0.069, 0.046, chamfer=0.08),
            boot_box_ring(cx, -0.148, 0.108, 0.067, 0.052, chamfer=0.08),
        ]
        build_loft_rings(bm, mid_sole_rings, closed_bottom=True, closed_top=True, mat_index=1)

        # 2. Boxy Sharp-Cornered White Toe Box & Vamp
        upper_rings = [
            boot_box_ring(cx, -0.142, 0.102, 0.062, 0.050, chamfer=0.08),
            boot_box_ring(cx, -0.140, 0.100, 0.061, 0.108, chamfer=0.08),
            boot_box_ring(cx, -0.126, 0.094, 0.058, 0.124, chamfer=0.08),
            boot_box_ring(cx, -0.056, 0.084, 0.051, 0.148, chamfer=0.08),
            boot_box_ring(cx, -0.042, 0.078, 0.049, 0.194, chamfer=0.08),
        ]
        build_loft_rings(bm, upper_rings, closed_bottom=True, closed_top=True, mat_index=0)

        # Flush recessed dark front tongue panel tucked cleanly BEHIND criss-cross laces (y_front matches vamp slope!)
        tongue_rings = [
            boot_box_ring(cx, -0.086, -0.068, 0.022, 0.124, chamfer=0.05),
            boot_box_ring(cx, -0.072, -0.054, 0.022, 0.144, chamfer=0.05),
            boot_box_ring(cx, -0.052, -0.036, 0.022, 0.172, chamfer=0.05),
        ]
        build_loft_rings(bm, tongue_rings, closed_bottom=True, closed_top=True, mat_index=2)

        # 3. Two Chunky Folded White Cuffs (Z=0.156..0.236, crisp boxy corners!)
        cuff1_rings = [
            boot_box_ring(cx, -0.044, 0.080, 0.053, 0.156, chamfer=0.08),
            boot_box_ring(cx, -0.054, 0.086, 0.059, 0.162, chamfer=0.08),
            boot_box_ring(cx, -0.052, 0.084, 0.058, 0.196, chamfer=0.08),
            boot_box_ring(cx, -0.040, 0.074, 0.050, 0.200, chamfer=0.08),
        ]
        build_loft_rings(bm, cuff1_rings, closed_bottom=True, closed_top=True, mat_index=0)

        cuff2_rings = [
            boot_box_ring(cx, -0.040, 0.076, 0.051, 0.196, chamfer=0.08),
            boot_box_ring(cx, -0.052, 0.086, 0.060, 0.202, chamfer=0.08),
            boot_box_ring(cx, -0.052, 0.086, 0.060, 0.236, chamfer=0.08),
            boot_box_ring(cx, -0.028, 0.064, 0.042, 0.238, chamfer=0.08),
            boot_box_ring(cx, -0.024, 0.060, 0.038, 0.210, chamfer=0.08),
        ]
        build_loft_rings(bm, cuff2_rings, closed_bottom=True, closed_top=False, mat_index=0)

        # 4. Crisp Eyelets + Criss-Cross Laces + Bow
        eyelet_z = [0.128, 0.142, 0.156, 0.170]
        eyelet_y = [-0.088, -0.074, -0.062, -0.053]
        for z_e, y_e in zip(eyelet_z, eyelet_y):
            for es in (-1.0, 1.0):
                m_e = Matrix.Translation((cx + es * 0.026, y_e, z_e)) @ Matrix.Diagonal((0.004, 0.004, 0.004, 1.0))
                res = bmesh.ops.create_cube(bm, size=2.0, matrix=m_e)
                for v in res["verts"]:
                    for f in v.link_faces:
                        f.material_index = 2

        for idx in range(len(eyelet_z) - 1):
            p_l0 = (cx - 0.026, eyelet_y[idx] - 0.004, eyelet_z[idx])
            p_r0 = (cx + 0.026, eyelet_y[idx] - 0.004, eyelet_z[idx])
            p_l1 = (cx - 0.026, eyelet_y[idx + 1] - 0.004, eyelet_z[idx + 1])
            p_r1 = (cx + 0.026, eyelet_y[idx + 1] - 0.004, eyelet_z[idx + 1])
            add_tube_segment(bm, p_l0, p_r1, 0.0036, 2, segs=4)
            add_tube_segment(bm, p_r0, p_l1, 0.0036, 2, segs=4)

        top_c = Vector((cx, eyelet_y[-1] - 0.006, eyelet_z[-1] + 0.002))
        for es in (-1.0, 1.0):
            p1 = top_c + Vector((es * 0.026, -0.003, 0.011))
            p2 = top_c + Vector((es * 0.030, -0.002, -0.002))
            add_tube_segment(bm, top_c, p1, 0.0032, 2, segs=4)
            add_tube_segment(bm, p1, p2, 0.0032, 2, segs=4)
            add_tube_segment(bm, p2, top_c, 0.0032, 2, segs=4)
            add_tube_segment(bm, top_c, top_c + Vector((es * 0.016, -0.005, -0.018)), 0.0030, 2, segs=4)

    return create_mesh_obj(
        "Geo_Boots", bm, [mats["boot_white"], mats["boot_sole"], mats["accent"]], col, smooth=False
    )


def build_expression_fx(mats, rig_obj, col):
    fx_objs = []

    def add_fx_driver(obj, active_idx):
        for prop_idx in range(3):
            drv = obj.driver_add("scale", prop_idx).driver
            drv.type = 'SCRIPTED'
            var = drv.variables.new()
            var.name = "expr"
            var.type = 'SINGLE_PROP'
            var.targets[0].id_type = 'OBJECT'
            var.targets[0].id = rig_obj
            var.targets[0].data_path = '["expression"]'
            drv.expression = f"1.0 if int(expr) == {active_idx} else 0.0"

    bm = bmesh.new()
    for (x0, z0, x1, z1, w) in [(0.135, 1.462, 0.148, 1.512, 0.012), (0.175, 1.445, 0.212, 1.485, 0.011)]:
        pts = [
            (x0 - w, -0.070, z0), (x0 + w, -0.070, z0),
            (x1 + w * 1.4, -0.070, z1), (x1 - w * 1.4, -0.070, z1),
        ]
        v_f = [bm.verts.new(Vector(p)) for p in pts]
        v_b = [bm.verts.new(Vector((p[0], p[1] + 0.008, p[2]))) for p in pts]
        bm.faces.new(v_f)
        bm.faces.new(list(reversed(v_b)))
        for k in range(4):
            nk = (k + 1) % 4
            bm.faces.new((v_f[k], v_b[k], v_b[nk], v_f[nk]))
    o = create_mesh_obj("FX_Happy_Marks", bm, mats["fx_pink"], col, smooth=False)
    add_fx_driver(o, 1)
    fx_objs.append(o)

    bm = bmesh.new()
    cx, cy, cz = 0.064, -0.128, 1.380
    for sx, sz in [(-1, 1), (1, 1), (-1, -1), (1, -1)]:
        m1 = Matrix.Translation((cx + sx * 0.010, cy, cz + sz * 0.014)) @ Matrix.Diagonal((0.0032, 0.004, 0.010, 1.0))
        m2 = Matrix.Translation((cx + sx * 0.015, cy, cz + sz * 0.006)) @ Matrix.Diagonal((0.009, 0.004, 0.0032, 1.0))
        bmesh.ops.create_cube(bm, size=2.0, matrix=m1)
        bmesh.ops.create_cube(bm, size=2.0, matrix=m2)
    o = create_mesh_obj("FX_Angry_Vein", bm, mats["fx_red"], col, smooth=False)
    add_fx_driver(o, 2)
    fx_objs.append(o)

    bm = bmesh.new()
    for off_x, tilt in [(0.155, -0.12), (0.200, -0.24)]:
        rot = Matrix.Rotation(tilt, 4, 'Y')
        m_bar = Matrix.Translation((off_x, -0.070, 1.475)) @ rot @ Matrix.Diagonal((0.008, 0.005, 0.029, 1.0))
        m_dot = Matrix.Translation((off_x - 0.005, -0.070, 1.430)) @ rot @ Matrix.Diagonal((0.008, 0.005, 0.008, 1.0))
        bmesh.ops.create_cube(bm, size=2.0, matrix=m_bar)
        bmesh.ops.create_cube(bm, size=2.0, matrix=m_dot)
    o = create_mesh_obj("FX_Surprised_Exclaim", bm, mats["fx_white"], col, smooth=False)
    add_fx_driver(o, 3)
    fx_objs.append(o)

    bm = bmesh.new()
    for bx, bz, sc in [(0.158, 1.475, 1.0), (0.205, 1.440, 0.85)]:
        pts_sq = [(bx + i * 0.009 * sc, -0.070, bz + (0.007 if i % 2 == 0 else -0.007) * sc) for i in range(5)]
        for i in range(len(pts_sq) - 1):
            add_tube_segment(bm, pts_sq[i], pts_sq[i + 1], 0.0032 * sc, 0, segs=4)
    o = create_mesh_obj("FX_Blush_Squiggle", bm, mats["fx_pink"], col, smooth=False)
    add_fx_driver(o, 5)
    fx_objs.append(o)

    bm = bmesh.new()
    for (zx, zz, sc) in [(0.165, 1.448, 0.020), (0.218, 1.498, 0.026)]:
        m_top = Matrix.Translation((zx, -0.070, zz + sc)) @ Matrix.Diagonal((sc, 0.004, sc * 0.25, 1.0))
        m_bot = Matrix.Translation((zx, -0.070, zz - sc)) @ Matrix.Diagonal((sc, 0.004, sc * 0.25, 1.0))
        m_diag = Matrix.Translation((zx, -0.070, zz)) @ Matrix.Rotation(math.radians(45), 4, 'Y') @ Matrix.Diagonal((sc * 1.2, 0.004, sc * 0.25, 1.0))
        bmesh.ops.create_cube(bm, size=2.0, matrix=m_top)
        bmesh.ops.create_cube(bm, size=2.0, matrix=m_bot)
        bmesh.ops.create_cube(bm, size=2.0, matrix=m_diag)
    o = create_mesh_obj("FX_Sleepy_Zzz", bm, mats["fx_blue"], col, smooth=False)
    add_fx_driver(o, 6)
    fx_objs.append(o)

    bm = bmesh.new()
    drop_rings = [
        box_ring(0.125, -0.118, 1.350, 0.002, 0.002, 0.25),
        box_ring(0.125, -0.118, 1.320, 0.010, 0.004, 0.25),
        box_ring(0.125, -0.118, 1.306, 0.008, 0.004, 0.25),
    ]
    build_loft_rings(bm, drop_rings, closed_bottom=True, closed_top=True)
    o = create_mesh_obj("FX_Sweatdrop", bm, mats["fx_blue"], col, smooth=False)
    add_fx_driver(o, 7)
    fx_objs.append(o)

    return fx_objs


def create_armature(col):
    arm_data = bpy.data.armatures.new("Char_Rig_Data")
    arm_data.display_type = 'STICK'
    arm_obj = bpy.data.objects.new("Char_Rig", arm_data)
    link_obj(arm_obj, col)

    arm_obj["expression"] = 0
    id_props = arm_obj.id_properties_ui("expression")
    id_props.update(min=0, max=7, description="0:Neutral, 1:Happy, 2:Angry, 3:Surprised, 4:Crying, 5:Blushing, 6:Sleepy, 7:Nervous")

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm_data.edit_bones

    def add_bone(name, head, tail, parent=None, connect=False, deform=True):
        b = eb.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        b.use_deform = deform
        if parent:
            b.parent = parent
            b.use_connect = connect
        return b

    root = add_bone("Root", (0, 0, 0), (0, -0.18, 0), deform=False)
    hips = add_bone("Hips", (0, 0.004, 0.725), (0, 0.004, 0.845), parent=root)
    spine = add_bone("Spine", (0, 0.004, 0.845), (0, 0.004, 0.970), parent=hips, connect=True)
    chest = add_bone("Chest", (0, 0.004, 0.970), (0, 0.006, 1.094), parent=spine, connect=True)
    neck = add_bone("Neck", (0, 0.008, 1.094), (0, 0.008, 1.158), parent=chest, connect=True)
    head = add_bone("Head", (0, 0.006, 1.158), (0, 0.006, 1.424), parent=neck, connect=True)

    add_bone("Ahoge", (0.0, 0.008, 1.448), (-0.010, 0.008, 1.504), parent=head)
    add_bone("Hair_Back", (0.0, 0.08, 1.32), (0.0, 0.17, 1.14), parent=head)
    for side, s in (("L", 1.0), ("R", -1.0)):
        add_bone(f"Ear_{side}", (s * 0.088, 0.018, 1.414), (s * 0.205, 0.105, 1.270), parent=head)

        sh = add_bone(f"Shoulder_{side}", (s * 0.04, 0.004, 1.058), (s * 0.146, 0.004, 0.996), parent=chest)
        ua = add_bone(f"UpperArm_{side}", (s * 0.146, 0.004, 0.996), (s * 0.286, 0.005, 0.980), parent=sh, connect=True)
        fa = add_bone(f"Forearm_{side}", (s * 0.286, 0.005, 0.980), (s * 0.410, 0.002, 0.986), parent=ua, connect=True)
        ha = add_bone(f"Hand_{side}", (s * 0.410, 0.002, 0.986), (s * 0.498, 0.0, 0.984), parent=fa, connect=True)
        add_bone(f"Thumb_{side}", (s * 0.428, -0.013, 0.988), (s * 0.460, -0.025, 1.002), parent=ha)

        th = add_bone(f"Thigh_{side}", (s * 0.080, 0.000, 0.725), (s * 0.086, -0.003, 0.456), parent=hips)
        sn = add_bone(f"Shin_{side}", (s * 0.086, -0.003, 0.456), (s * 0.114, 0.016, 0.220), parent=th, connect=True)
        ft = add_bone(f"Foot_{side}", (s * 0.114, 0.020, 0.220), (s * 0.114, -0.048, 0.046), parent=sn, connect=True)
        add_bone(f"Toe_{side}", (s * 0.114, -0.048, 0.046), (s * 0.114, -0.148, 0.022), parent=ft, connect=True)

    bpy.ops.object.mode_set(mode='OBJECT')
    arm_obj.show_in_front = True
    return arm_obj


def assign_rigid_weights(obj, arm_obj, bone_map_fn):
    mod = obj.modifiers.new(name="Armature", type='ARMATURE')
    mod.object = arm_obj
    obj.parent = arm_obj
    obj.matrix_parent_inverse = arm_obj.matrix_world.inverted()

    for v in obj.data.vertices:
        weights = bone_map_fn(v.co)
        for bname, w in weights.items():
            if w <= 0.0:
                continue
            vg = obj.vertex_groups.get(bname)
            if vg is None:
                vg = obj.vertex_groups.new(name=bname)
            vg.add([v.index], w, 'REPLACE')


def bind_meshes_to_rig(arm_obj, objs):
    assign_rigid_weights(objs["head"], arm_obj, lambda co: {"Head": 1.0})
    assign_rigid_weights(objs["hairclip"], arm_obj, lambda co: {"Head": 1.0})

    def hair_weights(co):
        if co.z > 1.450 and abs(co.y) < 0.032:
            return {"Ahoge": 1.0}
        if co.y > 0.075 and co.z < 1.30:
            t = max(0.0, min(1.0, (1.30 - co.z) / 0.14))
            return {"Head": 1.0 - 0.65 * t, "Hair_Back": 0.65 * t}
        return {"Head": 1.0}

    assign_rigid_weights(objs["hair"], arm_obj, hair_weights)
    assign_rigid_weights(
        objs["ears"], arm_obj,
        lambda co: {"Ear_L": 1.0} if co.x >= 0 else {"Ear_R": 1.0}
    )
    assign_rigid_weights(
        objs["choker"], arm_obj,
        lambda co: {"Neck": 1.0} if co.z >= 1.124 else {"Chest": 0.6, "Neck": 0.4}
    )
    assign_rigid_weights(
        objs["body_skin"], arm_obj,
        lambda co: {"Neck": 1.0} if co.z >= 1.116 else (
            {"Chest": 1.0} if abs(co.x) < 0.10 else
            ({"Shoulder_L": 0.6, "Chest": 0.4} if co.x >= 0 else {"Shoulder_R": 0.6, "Chest": 0.4})
        )
    )
    assign_rigid_weights(objs["bow"], arm_obj, lambda co: {"Chest": 1.0})

    def hand_weights(co):
        side = "L" if co.x >= 0 else "R"
        if 0.424 <= abs(co.x) <= 0.472 and co.y < -0.014 and co.z > 0.986:
            return {f"Thumb_{side}": 1.0}
        return {f"Hand_{side}": 1.0}

    assign_rigid_weights(objs["hands"], arm_obj, hand_weights)

    def boot_weights(co):
        side = "L" if co.x >= 0 else "R"
        if co.y < -0.095 and co.z < 0.08:
            return {f"Toe_{side}": 0.6, f"Foot_{side}": 0.4}
        return {f"Foot_{side}": 1.0}

    assign_rigid_weights(objs["boots"], arm_obj, boot_weights)

    bpy.context.view_layer.objects.active = arm_obj
    for key in ("top", "skirt", "tights"):
        obj = objs[key]
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        arm_obj.select_set(True)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.parent_set(type='ARMATURE_AUTO')

        bpy.ops.object.select_all(action='DESELECT')
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.vertex_group_limit_total(limit=4)
        bpy.ops.object.vertex_group_normalize_all(lock_active=False)
        for v in obj.data.vertices:
            for g in v.groups:
                if g.weight > 1.0:
                    g.weight = 1.0
                elif g.weight < 0.0:
                    g.weight = 0.0
        obj.data.validate(verbose=False)

    bpy.context.view_layer.objects.active = arm_obj
    tail_mat = Matrix.Translation(arm_obj.data.bones["Head"].tail_local) @ arm_obj.data.bones["Head"].matrix_local.to_3x3().to_4x4()
    inv_head_tail = (arm_obj.matrix_world @ tail_mat).inverted()
    for fx in objs["fx"]:
        fx.parent = arm_obj
        fx.parent_type = 'BONE'
        fx.parent_bone = "Head"
        fx.matrix_parent_inverse = inv_head_tail


def setup_studio_and_cameras(col):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.taa_render_samples = 32
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'

    world = bpy.data.worlds.new("Studio_World")
    scene.world = world
    nt = world.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()

    lp = nodes.new("ShaderNodeLightPath")
    lp.location = (-350, 200)

    bg_cam = nodes.new("ShaderNodeBackground")
    bg_cam.location = (-100, 120)
    bg_cam.inputs["Color"].default_value = srgb_to_linear((195, 193, 214))
    bg_cam.inputs["Strength"].default_value = 1.0

    bg_lit = nodes.new("ShaderNodeBackground")
    bg_lit.location = (-100, -60)
    bg_lit.inputs["Color"].default_value = srgb_to_linear((216, 211, 234))
    bg_lit.inputs["Strength"].default_value = 0.14

    mix_sh = nodes.new("ShaderNodeMixShader")
    mix_sh.location = (160, 40)
    links.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    links.new(bg_lit.outputs["Background"], mix_sh.inputs[1])
    links.new(bg_cam.outputs["Background"], mix_sh.inputs[2])

    out_w = nodes.new("ShaderNodeOutputWorld")
    out_w.location = (380, 40)
    links.new(mix_sh.outputs["Shader"], out_w.inputs["Surface"])

    bm_fl = bmesh.new()
    bmesh.ops.create_cone(bm_fl, cap_ends=True, cap_tris=False, segments=32, radius1=0.72, radius2=0.72, depth=0.004)
    fl_mat = make_ao_material("Mat_Studio_Pedestal", (184, 182, 206), roughness=0.98, specular=0.01, emission_strength=0.45, cel_shading=False)
    floor = create_mesh_obj("Studio_Floor", bm_fl, fl_mat, col, smooth=True)
    floor.location = (0, 0, -0.002)

    # Crisp directional WuWa cel key sun + gentle lavender fill/rim (balanced for 0.56 cel emission without clipping!)
    sun_d = bpy.data.lights.new(name="Light_Key", type='SUN')
    sun_d.energy = 0.85
    sun_d.angle = math.radians(8.0)
    sun_d.color = srgb_to_linear((255, 250, 252))[:3]
    sun_o = bpy.data.objects.new("Light_Key", sun_d)
    sun_o.location = (1.6, -2.6, 2.3)
    sun_o.rotation_euler = (Vector((0, 0, 0.85)) - sun_o.location).to_track_quat('-Z', 'Y').to_euler()
    link_obj(sun_o, col)

    def add_area_light(name, loc, target, energy, size, color255=(255, 255, 255)):
        ld = bpy.data.lights.new(name=name, type='AREA')
        ld.energy = energy
        ld.size = size
        ld.color = srgb_to_linear(color255)[:3]
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        direction = Vector(target) - Vector(loc)
        lo.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
        link_obj(lo, col)
        return lo

    add_area_light("Light_Fill", (-1.8, -2.2, 1.4), (0, 0, 0.85), energy=10.0, size=3.4, color255=(232, 234, 255))
    add_area_light("Light_Rim", (0.2, 2.3, 2.0), (0, 0, 0.90), energy=16.0, size=2.4, color255=(244, 240, 255))

    cam_data = bpy.data.cameras.new("Cam_Hero")
    cam_data.lens = 58.0
    cam_obj = bpy.data.objects.new("Cam_Hero", cam_data)
    cam_obj.location = (1.28, -2.42, 0.98)
    direction = Vector((0.0, 0.0, 0.80)) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    link_obj(cam_obj, col)
    scene.camera = cam_obj
    return cam_obj


def create_dual_pose_keyframes(arm_obj):
    """Frame 1 = Rest Turnaround T-Pose; Frame 2 = Relaxed Natural WuWa Showcase Pose (no stiffness!)."""
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 2

    def rotate_bone_world(bone_name, axis_vec, deg):
        pb = arm_obj.pose.bones.get(bone_name)
        if pb is None:
            return
        pb.rotation_mode = 'QUATERNION'
        local_axis = pb.bone.matrix_local.to_3x3().inverted() @ Vector(axis_vec).normalized()
        q = Quaternion(local_axis.normalized(), math.radians(deg))
        pb.rotation_quaternion = q @ pb.rotation_quaternion

    # Frame 1: exact zeroed rest pose
    scene.frame_set(1)
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.location = Vector((0.0, 0.0, 0.0))
        pb.keyframe_insert(data_path="rotation_quaternion", frame=1)
        pb.keyframe_insert(data_path="location", frame=1)

    # Frame 2: Natural relaxed stylized game showcase pose
    scene.frame_set(2)
    rotate_bone_world("Hips", (0, 0, 1), -4.0)
    rotate_bone_world("Chest", (0, 0, 1), 6.0)
    rotate_bone_world("Chest", (1, 0, 0), 2.5)
    rotate_bone_world("Head", (0, 0, 1), -6.0)
    rotate_bone_world("Head", (0, 1, 0), -4.5)
    rotate_bone_world("Ear_L", (0, 1, 0), 5.0)
    rotate_bone_world("Ear_R", (0, 1, 0), -6.0)
    rotate_bone_world("Ahoge", (0, 1, 0), 7.0)

    # Graceful A-pose arm drop (~32 deg down + gentle forward elbow bend & hand relax)
    rotate_bone_world("Shoulder_L", (0, 1, 0), 7.0)
    rotate_bone_world("UpperArm_L", (0, 1, 0), 25.0)
    rotate_bone_world("UpperArm_L", (0, 0, 1), -5.0)
    rotate_bone_world("Forearm_L", (0, 0, 1), -14.0)
    rotate_bone_world("Forearm_L", (0, 1, 0), 6.0)
    rotate_bone_world("Hand_L", (0, 1, 0), -6.0)

    rotate_bone_world("Shoulder_R", (0, 1, 0), -7.0)
    rotate_bone_world("UpperArm_R", (0, 1, 0), -25.0)
    rotate_bone_world("UpperArm_R", (0, 0, 1), 5.0)
    rotate_bone_world("Forearm_R", (0, 0, 1), 14.0)
    rotate_bone_world("Forearm_R", (0, 1, 0), -6.0)
    rotate_bone_world("Hand_R", (0, 1, 0), 6.0)

    # Subtle natural contrapposto stance (keeps feet flat cleanly near floor)
    rotate_bone_world("Thigh_L", (0, 1, 0), 2.5)
    rotate_bone_world("Thigh_L", (1, 0, 0), 3.0)
    rotate_bone_world("Shin_L", (1, 0, 0), -5.0)
    rotate_bone_world("Foot_L", (1, 0, 0), 2.0)

    rotate_bone_world("Thigh_R", (0, 1, 0), -3.0)
    rotate_bone_world("Thigh_R", (1, 0, 0), -5.0)
    rotate_bone_world("Shin_R", (1, 0, 0), 7.0)
    rotate_bone_world("Foot_R", (1, 0, 0), -2.0)

    for pb in arm_obj.pose.bones:
        pb.keyframe_insert(data_path="rotation_quaternion", frame=2)
        pb.keyframe_insert(data_path="location", frame=2)


def render_verification(arm_obj, hero_cam, studio_col):
    scene = bpy.context.scene
    scene.render.image_settings.file_format = 'PNG'

    # Render Hero in Natural WuWa Frame 2 Pose!
    scene.frame_set(2)
    bpy.context.view_layer.update()
    scene.camera = hero_cam
    scene.render.resolution_x = 900
    scene.render.resolution_y = 1100
    scene.render.filepath = os.path.join(SCRATCH_DIR, "verify_hero.png")
    bpy.ops.render.render(write_still=True)

    # Render 4-view turnaround + 8 facial expressions cleanly at Frame 1 (Rest T-Pose)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    ortho_data = bpy.data.cameras.new("Cam_Ortho")
    ortho_data.type = 'ORTHO'
    ortho_data.ortho_scale = 1.72
    ortho_cam = bpy.data.objects.new("Cam_Ortho", ortho_data)
    link_obj(ortho_cam, studio_col)
    scene.camera = ortho_cam
    scene.render.resolution_x = 560
    scene.render.resolution_y = 900

    views = [
        ("front", (0.0, -3.0, 0.78), (0.0, 0.0, 0.78)),
        ("side_l", (3.0, 0.0, 0.78), (0.0, 0.0, 0.78)),
        ("back", (0.0, 3.0, 0.78), (0.0, 0.0, 0.78)),
        ("side_r", (-3.0, 0.0, 0.78), (0.0, 0.0, 0.78)),
    ]
    for name, loc, tgt in views:
        ortho_cam.location = loc
        ortho_cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(SCRATCH_DIR, f"verify_{name}.png")
        bpy.ops.render.render(write_still=True)

    face_cam_data = bpy.data.cameras.new("Cam_Face")
    face_cam_data.lens = 75.0
    face_cam = bpy.data.objects.new("Cam_Face", face_cam_data)
    link_obj(face_cam, studio_col)
    face_cam.location = (0.0, -1.28, 1.32)
    face_cam.rotation_euler = (Vector((0.0, 0.0, 1.29)) - face_cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = face_cam
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512

    for expr_id in range(8):
        arm_obj["expression"] = expr_id
        arm_obj.update_tag()
        bpy.context.view_layer.update()
        scene.render.filepath = os.path.join(SCRATCH_DIR, f"verify_face_{expr_id}.png")
        bpy.ops.render.render(write_still=True)

    arm_obj["expression"] = 0
    arm_obj.update_tag()
    bpy.context.view_layer.update()
    scene.camera = hero_cam

    bpy.data.objects.remove(ortho_cam, do_unlink=True)
    bpy.data.objects.remove(face_cam, do_unlink=True)


def set_viewport_shading():
    view_quat = (Vector((0.0, 0.0, 0.80)) - Vector((1.05, -2.05, 1.02))).to_track_quat('-Z', 'Y')
    for scr in bpy.data.screens:
        for area in scr.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.shading.type = 'MATERIAL'
                        space.shading.use_scene_world = True
                        space.shading.use_scene_lights = True
                        if space.region_3d is not None:
                            space.region_3d.view_perspective = 'PERSP'
                            space.region_3d.view_location = Vector((0.0, 0.0, 0.80))
                            space.region_3d.view_distance = 2.35
                            space.region_3d.view_rotation = view_quat


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    clear_scene()

    char_col = get_or_create_collection("PuppyGirl_Character")
    fx_col = get_or_create_collection("Expression_FX", parent=char_col)
    studio_col = get_or_create_collection("Studio")

    arm_obj = create_armature(char_col)
    mats = create_materials(arm_obj)

    objs = {
        "head": build_head(mats, char_col),
        "body_skin": build_body_skin(mats, char_col),
        "choker": build_choker_and_pendant(mats, char_col),
        "hair": build_hair(mats, char_col),
        "ears": build_puppy_ears(mats, char_col),
        "hairclip": build_hairclip(mats, char_col),
        "top": build_outfit_top(mats, char_col),
        "bow": build_chest_bow(mats, char_col),
        "hands": build_gloved_hands(mats, char_col),
        "skirt": build_skirt_and_shorts(mats, char_col),
        "tights": build_legs_tights(mats, char_col),
        "boots": build_boots(mats, char_col),
        "fx": build_expression_fx(mats, arm_obj, fx_col),
    }

    bind_meshes_to_rig(arm_obj, objs)
    create_dual_pose_keyframes(arm_obj)
    hero_cam = setup_studio_and_cameras(studio_col)

    bpy.ops.file.pack_all()
    render_verification(arm_obj, hero_cam, studio_col)
    set_viewport_shading()

    # Export glTF in Frame 1 Rest T-Pose
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    arm_obj.select_set(True)
    for k, v in objs.items():
        if k != "fx":
            v.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=GLB_PATH,
        export_format='GLB',
        use_selection=True,
        export_apply=False,
        export_animations=False,
    )

    # Save .blend on Frame 2 (relaxed WuWa Hero Pose; scrub to Frame 1 for exact T-Pose!)
    bpy.context.scene.frame_set(2)
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print("SUCCESS: Saved", BLEND_PATH, "and", GLB_PATH)


if __name__ == "__main__":
    main()
