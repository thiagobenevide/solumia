from types import SimpleNamespace

from esteira import hand_overlay as h


def test_one_euro_smooths_jitter_and_follows_motion():
    still = h.OneEuro(30, min_cutoff=1.0, beta=0.004)
    values = []
    for index in range(60):
        values.append(still(100 + (3 if index % 2 else -3)))
    assert max(values[30:]) - min(values[30:]) < 2.5  # ±3 px of jitter mostly removed
    moving = h.OneEuro(30, min_cutoff=1.0, beta=0.004)
    last = 0
    for index in range(30):
        last = moving(index * 40.0)  # fast hand: 1200 px/s
    assert 29 * 40 - last < 150  # follows with little lag


def test_slug_matches_simple_icons():
    assert h.slug("Canva logo") == "canva"
    assert h.slug("YouTube") == "youtube"
    assert h.slug("logo do Google Drive") == "googledrive"
    assert h.slug("Notion.so") == "notiondotso"


def test_two_hands_are_assigned_by_image_side():
    hands = [("Left", (900, 500, 80)), ("Right", (300, 500, 80))]
    sides = h.assign(hands, mirrored=False)
    assert sides["right"][0] == 300 and sides["left"][0] == 900
    sides = h.assign(hands, mirrored=True)
    assert sides["left"][0] == 300


def test_one_hand_uses_the_label_swapped_for_unmirrored_video():
    assert list(h.assign([("Left", (300, 500, 80))], mirrored=False)) == ["right"]
    assert list(h.assign([("Left", (300, 500, 80))], mirrored=True)) == ["left"]


def test_palm_center_and_length():
    points = []
    for _ in range(21):
        points.append(SimpleNamespace(x=0.5, y=0.5))
    points[0] = SimpleNamespace(x=0.5, y=0.6)
    x, y, length = h.palm(points, 1000, 1000)
    assert round(x) == 500 and round(y) == 520 and round(length) == 100


def test_envelope_pops_in_and_fades_out():
    assert h.envelope(0.9, 1, 5) == 0
    assert 0 < h.envelope(1.1, 1, 5) < 1
    assert h.envelope(3, 1, 5) == 1
    assert h.envelope(5.1, 1, 5) == 0


def test_windows_from_voice_commands():
    commands = [
        {
            "at": 12.0,
            "action": {
                "kind": "hand_overlay",
                "left_hand": "YouTube logo",
                "right_hand": "Canva logo",
                "seconds": 0,
            },
        },
        {"at": None, "action": {"kind": "hand_overlay", "right_hand": "x"}},
        {"at": 3.0, "action": {"kind": "scene3d", "brief": "rocket"}},
    ]
    assert h.windows(commands) == [(12.0, 17.0, {"left": "YouTube logo", "right": "Canva logo"})]
