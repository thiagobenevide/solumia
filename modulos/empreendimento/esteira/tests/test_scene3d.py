import pytest
from esteira import scene3d
from esteira.scene3d import Scene, ShotPlan, Storyboard
from pydantic import ValidationError

FACTS = [{"id": 0, "achado": "Em vácuo, a consciência se perde em cerca de 15 segundos."}]


def legacy(**extra):
    data = {
        "title": "Traje rompido",
        "duration": 8,
        "stars": True,
        "objects": [
            {"id": "torso", "kind": "cube"},
            {"id": "helmet", "kind": "sphere", "parent": "torso", "location": [0, 0, 1.2]},
            {"id": "label", "kind": "text", "text": "15 s"},
        ],
        "camera": {"look_at": "torso"},
        "keys": [{"target": "torso", "time": 4, "property": "rotation", "value": [0, 90, 0]}],
        "must_show": ["astronaut floating"],
        "claims": [{"text": "consciência perdida em ~15 s", "fact": 0}],
    }
    data.update(extra)
    return Scene.model_validate(data)


def story(**extra):
    data = {
        "title": "Traje rompido",
        "stars": True,
        "objects": [
            {"id": "astro", "kind": "astronaut"},
            {"id": "station", "kind": "station", "near": "astro", "side": "behind"},
        ],
        "shots": [
            {"beat": "flutua perto da estação", "seconds": 6, "subject": "astro"},
            {"beat": "o traje rasga", "seconds": 7, "subject": "astro", "fact": 0},
        ],
    }
    data.update(extra)
    return Storyboard.model_validate(data)


def plans():
    first = ShotPlan(actions=[{"target": "astro", "kind": "float", "start": 0, "end": 9}])
    second = ShotPlan(
        framing="detail",
        actions=[
            {"target": "astro", "kind": "tear", "start": 1, "end": 2},
            {"target": "astro", "kind": "leak", "start": 1.5, "end": 7},
        ],
    )
    return [first, second]


def test_valid_legacy_scene_has_no_problems():
    assert scene3d.problems(legacy(), FACTS) == []


def test_references_and_grounding_are_checked():
    scene = legacy(
        keys=[{"target": "ghost", "time": 20, "property": "location", "value": [0, 0, 1]}],
        claims=[{"text": "o sangue ferve", "fact": 7}],
        camera={"look_at": "nothing"},
    )
    errors = " | ".join(scene3d.problems(scene, FACTS))
    assert "unknown object ghost" in errors
    assert "after the end" in errors
    assert "camera looks at unknown" in errors
    assert "without a source fact" in errors


def test_schema_rejects_bad_ids_and_vectors():
    with pytest.raises(ValidationError):
        legacy(objects=[{"id": "Bad Id", "kind": "cube"}])
    with pytest.raises(ValidationError):
        legacy(objects=[{"id": "a", "kind": "cube", "location": [0, 0]}])


def test_timeline_is_authoritative_and_clamps_to_the_shot():
    scene = scene3d.assemble(story(), plans())
    assert scene.duration == 13
    assert [shot.start for shot in scene.shots] == [0, 6]
    starts = []
    for action in scene.actions:
        starts.append((action.kind, action.start, action.end))
    assert starts == [("float", 0, 6), ("tear", 7, 8), ("leak", 7.5, 13)]
    assert scene.shots[1].fact == 0
    assert scene3d.problems(scene, FACTS) == []


def test_shot_errors_point_to_their_shot():
    bad = [
        ShotPlan(),
        ShotPlan(
            actions=[
                {"target": "station", "kind": "struggle", "end": 2},
                {"target": "ghost", "kind": "float", "end": 1},
            ]
        ),
    ]
    scene = scene3d.assemble(story(), bad)
    errors = scene3d.problems(scene, [])
    assert "shot 1: beat cites fact 0, which is not in the pack" in errors
    assert "shot 1: struggle only works on an astronaut or a person" in errors
    by_shot = scene3d.per_shot(errors)
    assert list(by_shot) == [1] and len(by_shot[1]) == 3


def test_semantic_placement_refers_to_cast():
    bad = story(
        objects=[
            {"id": "astro", "kind": "astronaut"},
            {"id": "crate", "kind": "model", "asset": "wooden crate", "near": "ship"},
        ]
    )
    errors, _ = scene3d.object_problems(bad.objects)
    assert errors == ["crate: near ship does not exist"]


def test_normalize_turns_asset_words_into_prefabs_and_models():
    board = story(
        objects=[
            {"id": "astro", "kind": "asset", "asset": "Astronaut"},
            {"id": "crate", "kind": "asset", "asset": "wooden crate"},
        ]
    )
    board = scene3d.normalize(board)
    assert board.objects[0].kind == "astronaut" and board.objects[1].kind == "model"


def test_build_plans_storyboard_then_each_shot(tmp_path, monkeypatch):
    monkeypatch.setattr(scene3d, "OUTPUT", tmp_path)
    monkeypatch.setattr(scene3d, "BLENDER", tmp_path / "missing")
    monkeypatch.setattr(scene3d, "load_facts", lambda pack: FACTS)
    monkeypatch.setattr(scene3d, "storyboard",
                        lambda brief, facts, seconds, feedback="", words=None: story())
    shots = plans()
    monkeypatch.setattr(scene3d, "plan_shot",
                        lambda board, index, facts, feedback="", words=None: shots[index])
    monkeypatch.setattr(scene3d, "resolve_assets", lambda data: data)
    scene = scene3d.build("astronauta com traje rompido", render=True, seconds=13)
    assert scene.duration == 13 and len(scene.shots) == 2
    assert (tmp_path / "astronauta-com-traje-rompido" / "scene.runner.json").exists()


def test_repair_note_carries_the_shot_and_problems():
    note = scene3d.repair_note(plans()[1], ["0: the tear is hidden"])
    assert "the tear is hidden" in note and '"framing":"detail"' in note


def test_issue_numbers_map_to_shots():
    assert scene3d.issue_shot("2: astronaut cut off", 3) == 2
    assert scene3d.issue_shot("Image 1: too dark", 3) == 1
    assert scene3d.issue_shot("too dark", 3) == 0


def test_guards_fix_planet_size_and_piled_objects():
    board = story(
        objects=[
            {"id": "astro", "kind": "astronaut"},
            {"id": "earth", "kind": "earth", "scale": [6371000, 6371000, 6371000]},
            {"id": "crate", "kind": "model", "asset": "wooden crate"},
        ]
    )
    board = scene3d.normalize(board)
    earth, crate = board.objects[1], board.objects[2]
    assert earth.scale == [1000.0, 1000.0, 1000.0]
    assert earth.near == "astro" and earth.side == "below"
    assert crate.near == "astro" and crate.side == "right"


def test_length_is_rescaled_to_what_was_asked():
    board = scene3d.fit_length(story(), 26)
    assert [beat.seconds for beat in board.shots] == [12.0, 14.0]


def test_unmatched_models_are_left_out():
    data = {
        "objects": [
            {"id": "astro", "kind": "astronaut"},
            {"id": "suit", "kind": "model", "near": "", "parent": ""},
            {"id": "box", "kind": "cube", "near": "suit", "parent": ""},
        ],
        "actions": [{"target": "suit"}, {"target": "astro"}],
        "shots": [{"subject": "suit", "actions": [{"target": "suit"}]}],
    }
    scene3d.drop_objects(data, {"suit"})
    assert [thing["id"] for thing in data["objects"]] == ["astro", "box"]
    assert data["objects"][1]["near"] == "" and data["actions"] == [{"target": "astro"}]
    assert data["shots"][0] == {"subject": "astro", "actions": []}


def test_planets_go_to_the_sky_on_a_surface():
    board = story(
        ground="moon",
        objects=[
            {"id": "astro", "kind": "astronaut"},
            {"id": "earth", "kind": "earth", "scale": [400, 400, 400]},
        ],
    )
    earth = scene3d.normalize(board).objects[1]
    assert earth.near == "" and earth.location[1] > 0 and earth.location[2] > 0
    walking = ShotPlan(actions=[{"target": "astro", "kind": "walk", "end": 3}])
    scene = scene3d.assemble(board, [walking, ShotPlan()])
    assert scene.ground == "moon" and scene3d.problems(scene, FACTS) == []


def test_moon_object_on_the_moon_ground_is_dropped():
    board = story(
        ground="moon",
        objects=[
            {"id": "surface", "kind": "moon"},
            {"id": "earth", "kind": "earth"},
            {"id": "astro", "kind": "astronaut"},
        ],
        shots=[{"beat": "a superfície", "seconds": 4, "subject": "surface"}],
    )
    board = scene3d.normalize(board)
    ids = []
    for thing in board.objects:
        ids.append(thing.id)
    assert ids == ["astro", "earth"] and board.shots[0].subject == "astro"


def test_consecutive_identical_shots_are_varied():
    same = [
        ShotPlan(framing="wide", angle="side"),
        ShotPlan(framing="wide", angle="side"),
        ShotPlan(framing="close", angle="front"),
    ]
    scene3d.vary_shots(same)
    sizes = []
    for plan in same:
        sizes.append((plan.framing, plan.angle))
    assert sizes == [("wide", "side"), ("medium", "three_quarter"), ("close", "front")]


def test_earth_ground_follows_the_setting():
    assert scene3d.ground_surface("earth", "sunny city street") == "asphalt_02"
    assert scene3d.ground_surface("earth", "car dealership showroom") == "asphalt_02"
    assert scene3d.ground_surface("earth", "bank office interior") == "marble_tiles"
    assert scene3d.ground_surface("moon", "city") == scene3d.GROUND_TEXTURE["moon"]


def test_a_room_never_leads_and_stays_around_the_cast():
    board = story(objects=[{"id": "office", "kind": "room", "text": "office"},
                           {"id": "boss", "kind": "person", "text": "old asian man, suit"},
                           {"id": "key", "kind": "car_key", "parent": "boss", "hold": "right"}],
                  shots=[{"beat": "o chefe", "seconds": 4, "subject": "boss"}])
    board = scene3d.normalize(board)
    assert board.objects[0].id == "boss" and board.objects[-1].id == "office"
    assert board.objects[-1].location == [0.0, 0.0, 0.0] and board.objects[-1].near == ""


def test_only_characters_hold_things():
    scene = scene3d.Scene.model_validate({
        "title": "t", "duration": 4, "must_show": ["x"],
        "objects": [{"id": "box", "kind": "cube"}, {"id": "key", "kind": "car_key",
                                                    "parent": "box", "hold": "right"}],
        "shots": [{"beat": "b", "seconds": 4, "subject": "box", "start": 0}]})
    assert any("can hold it" in error for error in scene3d.problems(scene, []))


def test_room_kind_from_words():
    from esteira import scene3d_rooms
    assert scene3d_rooms.room_kind("car dealership") == "dealership"
    assert scene3d_rooms.room_kind("sala de estar da casa") == "living_room"
    assert scene3d_rooms.room_kind("agência do banco") == "bank"
    assert scene3d_rooms.room_kind("anything") == "office"


def test_hand_over_needs_a_receiving_character():
    scene = scene3d.Scene.model_validate({
        "title": "t", "duration": 4, "must_show": ["x"],
        "objects": [{"id": "seller", "kind": "person"}, {"id": "box", "kind": "cube"},
                    {"id": "key", "kind": "car_key", "parent": "seller", "hold": "right"}],
        "shots": [{"beat": "b", "seconds": 4, "subject": "seller", "start": 0,
                   "actions": [{"target": "key", "kind": "hand_over", "to": "box",
                                "start": 0, "end": 3}]}]})
    assert any("hand_over needs" in error for error in scene3d.problems(scene, []))


def test_either_hand_takes_the_free_one():
    board = story(objects=[{"id": "boss", "kind": "person", "text": "man, suit"},
                           {"id": "key", "kind": "car_key", "parent": "boss", "hold": "right"},
                           {"id": "phone", "kind": "phone", "parent": "boss", "hold": "either"},
                           {"id": "buyer", "kind": "person", "text": "woman"},
                           {"id": "card", "kind": "card", "parent": "buyer", "hold": "either"}],
                  shots=[{"beat": "o chefe", "seconds": 4, "subject": "boss"}])
    holds = {}
    for thing in scene3d.normalize(board).objects:
        holds[thing.id] = thing.hold
    assert holds["phone"] == "left" and holds["card"] == "right" and holds["key"] == "right"


def test_walking_next_to_a_moon_sphere_becomes_the_moon_ground():
    board = story(
        objects=[
            {"id": "astronaut", "kind": "astronaut"},
            {"id": "moon", "kind": "moon", "scale": [100, 100, 100]},
            {"id": "earth", "kind": "earth", "scale": [150, 150, 150]},
        ],
        shots=[{"beat": "The astronaut walks slowly across the lunar surface", "seconds": 7,
                "subject": "astronaut"}],
    )
    board = scene3d.normalize(board)
    ids = []
    for thing in board.objects:
        ids.append(thing.id)
    assert board.ground == "moon" and ids == ["astronaut", "earth"]
    assert board.objects[1].location[1] > 0 and board.objects[1].location[2] > 0  # in the sky
    plan = ShotPlan(actions=[{"target": "astronaut", "kind": "walk", "start": 0, "end": 7},
                             {"target": "astronaut", "kind": "float", "start": 0, "end": 7}])
    scene = scene3d.assemble(board, [plan])
    kinds = []
    for action in scene.actions:
        kinds.append(action.kind)
    assert kinds == ["walk"]


def test_a_spacewalk_keeps_the_planets_as_spheres():
    board = story(
        objects=[{"id": "astronaut", "kind": "astronaut"}, {"id": "moon", "kind": "moon"}],
        shots=[{"beat": "A spacewalk in orbit, the Moon below", "seconds": 5,
                "subject": "astronaut"}],
    )
    assert scene3d.normalize(board).ground == "none"


def test_moon_ground_is_found_in_portuguese_beats():
    board = story(
        objects=[{"id": "astronaut", "kind": "astronaut"}, {"id": "moon", "kind": "moon"}],
        shots=[{"beat": "Um astronauta caminha lentamente pela superfície lunar", "seconds": 5,
                "subject": "astronaut"}],
    )
    assert scene3d.normalize(board).ground == "moon"


def spoken(text, start=0.0):
    words = []
    clock = start
    for token in text.split():
        words.append({"p": token, "ini": round(clock, 2), "fim": round(clock + 0.3, 2)})
        clock += 0.4
        if token.endswith("."):
            clock += 0.6
    return words


def test_cuts_fall_on_the_phrase_end_nearest_to_them():
    words = spoken("O traje é branco e pesa muito. Agora ele rasga e o ar escapa rápido.", 3.0)
    board = story()  # shots of 6 s and 7 s
    scene3d.fit_to_narration(board, words, 13.0)
    first_phrase_end = words[6]["fim"]
    assert board.shots[0].seconds == round(first_phrase_end, 2)
    assert round(board.shots[0].seconds + board.shots[1].seconds, 2) == 13.0


def test_an_action_starts_on_its_cue_word():
    words = spoken("O traje parece firme. De repente ele rasga no peito.", start=6.0)
    board = story()
    plans = [ShotPlan(), ShotPlan(actions=[{"target": "astro", "kind": "tear", "start": 0,
                                            "end": 2, "cue": "rasga"}])]
    scene = scene3d.assemble(board, plans, words)
    tear = scene.actions[0]
    said = words[7]["ini"]
    assert words[7]["p"] == "rasga" and tear.start == said and tear.end == said + 2


def test_narration_text_is_timed_from_the_window():
    words = spoken("Primeira frase aqui. Segunda frase.")
    text = scene3d.narration_text(words, 0.0, 10.0)
    assert text.splitlines()[0] == "0.0s: Primeira frase aqui."
    assert text.splitlines()[1].endswith("Segunda frase.")
    assert scene3d.narration_text([], 0.0, 5.0) == "(none)"


def test_look_at_needs_an_existing_object():
    board = story(objects=[{"id": "astro", "kind": "astronaut"}, {"id": "earth", "kind": "earth"}])
    good = ShotPlan(actions=[{"target": "astro", "kind": "look_at", "to": "earth", "start": 1,
                              "end": 4}])
    bad = ShotPlan(actions=[{"target": "astro", "kind": "look_at", "to": "mars", "start": 1,
                             "end": 4}])
    found_good = scene3d.problems(scene3d.assemble(board, [good, ShotPlan()]), FACTS)
    found_bad = scene3d.problems(scene3d.assemble(board, [bad, ShotPlan()]), FACTS)
    assert not any("look_at" in problem for problem in found_good)
    assert any("look_at needs" in problem for problem in found_bad)
