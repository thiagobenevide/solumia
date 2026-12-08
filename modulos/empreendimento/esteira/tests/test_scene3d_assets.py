import json

from esteira import scene3d_assets as assets

CATALOG = {
    "texture": [
        {"slug": "metal_plate", "text": "Metal Plate, metal, plates, rusty"},
        {"slug": "concrete_wall", "text": "Concrete Wall, concrete, wall"},
    ],
    "hdri": [],
    "model": [{"slug": "wooden_crate_01", "text": "Wooden Crate, crate, wood"}],
}


def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "FOLDER", tmp_path)
    monkeypatch.setattr(assets, "CATALOG", tmp_path / "catalog.json")
    (tmp_path / "catalog.json").write_text(json.dumps(CATALOG))
    monkeypatch.setattr(assets.embeddings, "available", lambda: False)


def test_lexical_search_without_embeddings(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    assert assets.search("rusty metal", "texture")[0][1] == "metal_plate"
    assert assets.search("", "texture") == []


def test_resolve_downloads_only_the_chosen_asset(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    asked = []
    monkeypatch.setattr(
        assets, "FETCH", {"texture": lambda slug: asked.append(slug) or {"diff": "x"}}
    )
    assert assets.resolve("concrete wall", "texture") == ("concrete_wall", {"diff": "x"})
    assert asked == ["concrete_wall"]


def test_packs_a_scene_needs():
    from esteira import scene3d_packs as packs
    data = {"ground": "moon", "objects": [{"kind": "saturn"}, {"kind": "model"},
                                          {"kind": "astronaut"}]}
    assert packs.needed(data) == ["moon", "solar_system", "spacecraft"]


def test_body_photo_takes_the_largest_installed_map(tmp_path, monkeypatch):
    from esteira import scene3d_packs as packs
    monkeypatch.setattr(packs, "PLANETS", tmp_path)
    (tmp_path / "saturn_4k.jpg").write_bytes(b"x")
    (tmp_path / "saturn_ring_alpha_8k.png").write_bytes(b"x")
    photo = packs.body_photo("saturn")
    assert photo["color"].endswith("saturn_4k.jpg") and photo["ring"].endswith("8k.png")


def test_nasa_models_are_fetched_from_the_repository(monkeypatch, tmp_path):
    from esteira import scene3d_assets as assets
    seen = []
    monkeypatch.setattr(assets, "FOLDER", tmp_path)
    monkeypatch.setattr(assets, "download", lambda url, target: seen.append(url) or target)
    assets.fetch_model("nasa:Hubble Space Telescope (A)/Hubble.glb")
    assert seen[0].endswith("3D%20Models/Hubble%20Space%20Telescope%20%28A%29/Hubble.glb")
