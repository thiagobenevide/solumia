import json

from esteira import blend_study

REPORT = {
    "blender_version": "4.2.0", "file_mb": 300.0,
    "scenes": [{"render": {"engine": "CYCLES", "resolution": [1920, 1080, 100], "fps": 30.0,
                           "view_transform": "AgX", "look": "None", "samples": 512,
                           "motion_blur": True, "exposure": 0.0},
                "world": {"hdri": True, "strength": 0.5}}],
    "cameras": {"lens_mm": {"median": 50, "count": 2}, "with_dof": 2, "animated": 1},
    "lights": {"types": {"AREA": 3}, "area_size_m": {"median": 1.0},
               "energy": {"AREA": {"median": 120}}},
    "armatures": [{"bones": 120, "deform_bones": 90, "side_naming": "dot_LR",
                   "families": ["rigify"], "constraints": {"IK": 4}, "drivers": 12}],
    "meshes": {"shape_keys": {"max": 60}, "physics": {"CLOTH": 1}, "modifiers": {"SUBSURF": 2},
               "subsurf_render_levels": {"2": 2}, "hair_systems": 1},
    "animation": {"frames": {"median": 240}, "keys_per_curve_per_frame": {"median": 0.1},
                  "interpolation": {"BEZIER": 100}, "nla_tracks": 0},
    "materials": {"node_types": {"ShaderNodeBsdfPrincipled": 4}, "nodes_per_material": 8,
                  "subsurface_skin": 1, "normal_maps": 3},
    "images": {"images": 10, "packed": 10, "missing_files": 0},
    "problems": {"negative_scale": 1},
}


def test_knowledge_digest_has_every_section(tmp_path, monkeypatch):
    monkeypatch.setattr(blend_study, "FOLDER", tmp_path)
    monkeypatch.setattr(blend_study, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(blend_study, "KNOWLEDGE", tmp_path / "knowledge.md")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "a.json").write_text(json.dumps(REPORT))
    text = blend_study.write_knowledge().read_text()
    for heading in ("Render and color", "Lights, world and cameras", "Characters",
                    "Animation", "Shading", "Recurring problems"):
        assert heading in text
    assert "rigify (1)" in text and "CYCLES (1)" in text and "negative_scale 1" in text


def test_middle_and_tally():
    assert blend_study.middle([3, 1, 2, None]) == "2 (range 1-3, n=3)"
    assert blend_study.tally(["a", "b", "a"]) == "a (2), b (1)"
