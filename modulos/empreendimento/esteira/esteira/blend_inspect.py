"""Structure of a .blend file as a compact JSON report (runs inside Blender:
`blender -b <file> --factory-startup -P blend_inspect.py -- <report.json>`).

What a reference project teaches about building scenes, characters and animation: render and
color settings, camera and light rigs, armatures (size, naming convention, IK, drivers), shape
keys, modifier stacks, physics, actions (length, key density, interpolation), material node
patterns, and problems (missing textures, negative or unapplied scale, heavy meshes, orphans).

Only structure is kept: counts, types, settings and naming *conventions*; never object,
material or file names, and nothing is rendered or exported.
"""
import json
import os
import re
import sys

import bpy

HEAVY_MESH = 1_000_000  # polygons in one mesh: slow viewport, a candidate for decimation
SIDE_STYLES = {  # bone naming convention → pattern of a left/right bone name
    "dot_LR": r"\.(L|R)(\.\d+)?$", "underscore_lr": r"_(l|r|L|R)$",
    "word_left_right": r"(?i)(left|right)", "prefix_lr": r"^(L|R)_",
}
RIG_FAMILIES = {  # bone name pattern → rig family
    "rigify": r"^(DEF|ORG|MCH)-", "mixamo": r"^mixamorig", "valve_biped": r"^ValveBiped",
    "unreal": r"^(pelvis|spine_0\d|clavicle_[lr])$", "daz_genesis": r"^(lShldrBend|rShldrBend)",
    "mmd": r"^(上半身|下半身|センター)", "makehuman_game": r"^(upperarm|thigh)_(l|r)$",
}


def histogram(values):
    counts = {}
    for value in values:
        counts[str(value)] = counts.get(str(value), 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: -pair[1]))


def spread(values):
    if not values:
        return {}
    ordered = sorted(values)
    return {"min": round(ordered[0], 3), "median": round(ordered[len(ordered) // 2], 3),
            "max": round(ordered[-1], 3), "count": len(ordered)}


# ---------------------------------------------------------------- scenes, cameras, lights

def render_settings(scene):
    render = scene.render
    info = {"engine": render.engine, "resolution": [render.resolution_x, render.resolution_y,
                                                    render.resolution_percentage],
            "fps": round(render.fps / render.fps_base, 3),
            "frames": [scene.frame_start, scene.frame_end],
            "motion_blur": render.use_motion_blur, "simplify": render.use_simplify,
            "view_transform": scene.view_settings.view_transform,
            "look": scene.view_settings.look, "exposure": scene.view_settings.exposure,
            "film_transparent": render.film_transparent}
    if render.engine == "CYCLES":
        cycles = scene.cycles
        info["samples"] = cycles.samples
        info["denoise"] = cycles.use_denoising
        info["max_bounces"] = cycles.max_bounces
    else:
        eevee = scene.eevee
        info["samples"] = getattr(eevee, "taa_render_samples", None)
        info["raytracing"] = getattr(eevee, "use_raytracing", None)
    return info


def world_info(scene):
    world = scene.world
    if world is None or not world.use_nodes:
        return {"nodes": False}
    kinds = []
    strength = None
    for node in world.node_tree.nodes:
        kinds.append(node.bl_idname)
        if node.bl_idname == "ShaderNodeBackground":
            strength = node.inputs["Strength"].default_value
    return {"nodes": True, "hdri": "ShaderNodeTexEnvironment" in kinds,
            "sky_texture": "ShaderNodeTexSky" in kinds, "strength": strength,
            "node_types": histogram(kinds)}


def animated(obj):
    return bool(obj.animation_data and obj.animation_data.action)


def camera_info(objects):
    lenses = []
    dof = 0
    moving = 0
    constrained = 0
    for obj in objects:
        if obj.type != "CAMERA":
            continue
        lenses.append(obj.data.lens)
        dof += 1 if obj.data.dof.use_dof else 0
        moving += 1 if animated(obj) else 0
        constrained += 1 if obj.constraints else 0
    return {"lens_mm": spread(lenses), "with_dof": dof, "animated": moving,
            "with_constraints": constrained}


def light_info(objects):
    kinds = []
    energy = {}
    sizes = []
    shadows_off = 0
    for obj in objects:
        if obj.type != "LIGHT":
            continue
        light = obj.data
        kinds.append(light.type)
        energy.setdefault(light.type, []).append(light.energy)
        if light.type == "AREA":
            sizes.append(light.size)
        shadows_off += 0 if light.use_shadow else 1
    spreads = {}
    for kind, values in energy.items():
        spreads[kind] = spread(values)
    return {"types": histogram(kinds), "energy": spreads, "area_size_m": spread(sizes),
            "without_shadow": shadows_off}


# ---------------------------------------------------------------- characters

def naming(bones):
    """Side convention and rig family guessed from bone names (the names are not kept)."""
    sides = {}
    for style, pattern in SIDE_STYLES.items():
        found = 0
        for name in bones:
            if re.search(pattern, name):
                found += 1
        sides[style] = found
    families = []
    for family, pattern in RIG_FAMILIES.items():
        for name in bones:
            if re.search(pattern, name):
                families.append(family)
                break
    side = max(sides, key=sides.get) if any(sides.values()) else "none"
    return side, families


def armature_info(obj):
    data = obj.data
    names = []
    deform = 0
    for bone in data.bones:
        names.append(bone.name)
        deform += 1 if bone.use_deform else 0
    side, families = naming(names)
    constraints = []
    shapes = 0
    for pose_bone in obj.pose.bones:
        for constraint in pose_bone.constraints:
            constraints.append(constraint.type)
        shapes += 1 if pose_bone.custom_shape else 0
    drivers = len(obj.animation_data.drivers) if obj.animation_data else 0
    collections = len(data.collections) if hasattr(data, "collections") else 0
    return {"bones": len(names), "deform_bones": deform, "side_naming": side,
            "families": families, "constraints": histogram(constraints),
            "custom_shapes": shapes, "drivers": drivers, "bone_collections": collections,
            "animated": animated(obj), "rigify_ui": "rig_id" in data}


def mesh_info(objects):
    polygons = []
    modifiers = []
    subsurf = []
    shape_keys = []
    physics = []
    hair = 0
    skinned = 0
    for obj in objects:
        if obj.type != "MESH":
            continue
        polygons.append(len(obj.data.polygons))
        for modifier in obj.modifiers:
            modifiers.append(modifier.type)
            if modifier.type == "SUBSURF":
                subsurf.append(modifier.render_levels)
            if modifier.type in ("CLOTH", "SOFT_BODY", "COLLISION", "FLUID", "DYNAMIC_PAINT"):
                physics.append(modifier.type)
            if modifier.type == "PARTICLE_SYSTEM":
                hair += 1 if modifier.particle_system.settings.type == "HAIR" else 0
            if modifier.type == "ARMATURE":
                skinned += 1
        if obj.data.shape_keys:
            shape_keys.append(len(obj.data.shape_keys.key_blocks))
        if obj.rigid_body:
            physics.append("RIGID_BODY")
    return {"count": len(polygons), "polygons_total": sum(polygons),
            "polygons_per_mesh": spread(polygons), "modifiers": histogram(modifiers),
            "subsurf_render_levels": histogram(subsurf), "shape_keys": spread(shape_keys),
            "physics": histogram(physics), "hair_systems": hair, "skinned_meshes": skinned}


# ---------------------------------------------------------------- animation

def action_info():
    lengths = []
    density = []
    interpolations = []
    fcurves = []
    for action in bpy.data.actions:
        start, end = action.frame_range
        lengths.append(end - start)
        keys = 0
        curves = action.fcurves if hasattr(action, "fcurves") else []
        fcurves.append(len(curves))
        for curve in curves:
            keys += len(curve.keyframe_points)
            for point in curve.keyframe_points:
                interpolations.append(point.interpolation)
        if curves and end > start:
            density.append(keys / len(curves) / (end - start))
    nla = 0
    for obj in bpy.data.objects:
        if obj.animation_data:
            nla += len(obj.animation_data.nla_tracks)
    return {"actions": len(lengths), "frames": spread(lengths), "fcurves": spread(fcurves),
            "keys_per_curve_per_frame": spread(density),
            "interpolation": histogram(interpolations), "nla_tracks": nla}


# ---------------------------------------------------------------- materials and images

def material_info():
    nodes = []
    subsurface = 0
    normal_maps = 0
    count = 0
    for material in bpy.data.materials:
        if not material.use_nodes or material.users == 0:
            continue
        count += 1
        for node in material.node_tree.nodes:
            nodes.append(node.bl_idname)
            if node.bl_idname == "ShaderNodeNormalMap":
                normal_maps += 1
            if node.bl_idname == "ShaderNodeBsdfPrincipled":
                weight = node.inputs.get("Subsurface Weight") or node.inputs.get("Subsurface")
                if weight is not None and not weight.is_linked and weight.default_value > 0:
                    subsurface += 1
    per_material = round(len(nodes) / count, 1) if count else 0
    return {"materials": count, "nodes_per_material": per_material,
            "node_types": dict(list(histogram(nodes).items())[:25]),
            "subsurface_skin": subsurface, "normal_maps": normal_maps}


def image_info():
    packed = 0
    missing = 0
    total = 0
    for image in bpy.data.images:
        if image.source != "FILE":
            continue
        total += 1
        if image.packed_file:
            packed += 1
        elif not os.path.exists(bpy.path.abspath(image.filepath)):
            missing += 1
    return {"images": total, "packed": packed, "missing_files": missing}


# ---------------------------------------------------------------- problems

def problems(objects):
    found = {}
    for obj in objects:
        scale = obj.scale
        if min(scale) < 0:
            found["negative_scale"] = found.get("negative_scale", 0) + 1
        uneven = max(scale) - min(scale) > 1e-3
        if obj.type == "MESH" and uneven and obj.modifiers:
            found["unapplied_scale_with_modifiers"] = found.get(
                "unapplied_scale_with_modifiers", 0) + 1
        if obj.type == "MESH" and len(obj.data.polygons) > HEAVY_MESH:
            found["heavy_meshes"] = found.get("heavy_meshes", 0) + 1
        if obj.hide_render and not obj.hide_get() and obj.type == "MESH":
            found["visible_but_not_rendered"] = found.get("visible_but_not_rendered", 0) + 1
        for modifier in obj.modifiers:
            if modifier.show_viewport != modifier.show_render:
                found["modifier_viewport_render_mismatch"] = found.get(
                    "modifier_viewport_render_mismatch", 0) + 1
    orphans = 0
    for collection in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.actions):
        for block in collection:
            orphans += 1 if block.users == 0 else 0
    found["orphan_blocks"] = orphans
    found["linked_libraries"] = len(bpy.data.libraries)
    return found


def report():
    objects = list(bpy.data.objects)
    armatures = []
    for obj in objects:
        if obj.type == "ARMATURE":
            armatures.append(armature_info(obj))
    types = []
    for obj in objects:
        types.append(obj.type)
    version = []
    for part in bpy.data.version:
        version.append(str(part))
    scenes = []
    for scene in bpy.data.scenes:
        scenes.append({"render": render_settings(scene), "world": world_info(scene),
                       "objects": len(scene.objects), "has_camera": scene.camera is not None})
    return {"blender_version": ".".join(version),
            "file_mb": round(os.path.getsize(bpy.data.filepath) / 1048576, 1),
            "scenes": scenes, "object_types": histogram(types),
            "cameras": camera_info(objects), "lights": light_info(objects),
            "armatures": armatures, "meshes": mesh_info(objects), "animation": action_info(),
            "materials": material_info(), "images": image_info(), "problems": problems(objects)}


def main():
    output = sys.argv[sys.argv.index("--") + 1]
    with open(output, "w", encoding="utf-8") as handle:
        json.dump(report(), handle, ensure_ascii=False, indent=1)


main()
