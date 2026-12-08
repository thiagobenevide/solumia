import json

from esteira import voice_commands as vc


def speech(text, start=0.0, gap=0.0):
    words = []
    clock = start
    for token in text.split():
        words.append({"p": token, "ini": clock, "fim": clock + 0.3})
        clock += 0.35 + gap
    return words


def test_finds_command_and_its_anchor():
    words = speech(
        "O vácuo mata rápido. IA, monta um astronauta andando na Lua. Ele não sente nada."
    )
    commands = vc.find(words)
    assert len(commands) == 1
    command = commands[0]
    assert command["text"] == "IA, monta um astronauta andando na Lua."
    assert words[command["i0"]]["p"] == "IA," and command["anchor"].startswith("Ele não sente")


def test_two_commands_and_other_hand():
    text = (
        "Veja isso. IA, coloca na minha mão a logo do Canva e na outra a do YouTube. Pronto. "
        "IA agora mostra um gráfico da inflação. Fim."
    )
    commands = vc.find(speech(text))
    assert len(commands) == 2
    assert commands[1]["text"] == "IA agora mostra um gráfico da inflação."


def test_ia_in_the_narration_is_not_a_command():
    assert vc.find(speech("A IA está mudando o mercado. Uma IA não monta nada sozinha.")) == []


def test_long_pause_ends_a_command_without_period():
    words = speech("IA, faz um gráfico de pizza")
    words += speech("e aqui seguimos", start=words[-1]["fim"] + 1.2)
    command = vc.find(words)[0]
    assert (
        command["text"] == "IA, faz um gráfico de pizza" and command["anchor"] == "e aqui seguimos"
    )


def test_cut_out_splits_kept_spans():
    words = speech("Primeira frase. IA, monta um foguete. Segunda frase.")
    span = {
        "i": 0,
        "j": len(words),
        "ini": 0,
        "fim": 9,
        "manter": True,
        "tipo": "tomada",
        "texto": "",
        "motivo": "",
        "confianca": 1.0,
    }
    result = vc.cut_out([span], words, vc.find(words))
    kept = []
    for part in result:
        kept.append((part["texto"], part["manter"]))
    assert kept == [
        ("Primeira frase.", True),
        ("IA, monta um foguete.", False),
        ("Segunda frase.", True),
    ]
    assert result[1]["tipo"] == "comando"


def test_anchor_time_in_the_edited_narration():
    edited = speech("Primeira frase. Ele não sente nada agora.", start=10)
    assert vc.anchor_time("Ele não sente nada.", edited) == edited[2]["ini"]
    assert vc.anchor_time("nada disso existe", edited) is None


def test_describe_hand_overlay():
    command = {
        "text": "IA, coloca...",
        "at": 12.5,
        "action": {"kind": "hand_overlay", "left_hand": "Canva logo", "right_hand": "YouTube logo"},
    }
    line = vc.describe(command)
    assert "12.50s" in line and "left: Canva logo" in line and "right: YouTube logo" in line


def test_voice_broll_cuts_the_planned_media_around_it():
    items = [{"ini": 0.0, "fim": 10.0, "src": "a"}, {"ini": 10.0, "fim": 20.0, "src": "b"}]
    forced = [{"ini": 8.0, "fim": 13.0, "src": "voz", "voz": True}]
    result = vc.overlay(items, forced)
    spans = []
    for item in result:
        spans.append((item["src"], item["ini"], item["fim"]))
    assert spans == [("a", 0.0, 8.0), ("voz", 8.0, 13.0), ("b", 13.0, 20.0)]


def test_windows_use_the_studio_clock():
    commands = [
        {
            "at": 10.0,
            "text": "IA, mostra imagens do mar.",
            "action": {"kind": "broll", "brief": "sea", "seconds": 0},
        },
        {"at": 20.0, "text": "IA, faz um gráfico.", "action": {"kind": "graphic", "seconds": 4}},
    ]
    assert vc.windows(commands, "broll", lambda t: t - 1) == [(9.0, 14.0, commands[0])]
    assert vc.windows(commands, "graphic")[0][:2] == (20.0, 24.0)


def test_graphic_request_steers_its_moment_and_broll_keeps_media():
    commands = [
        {
            "at": 5.0,
            "text": "IA, mostra um gráfico da inflação.",
            "action": {"kind": "graphic", "seconds": 0},
        },
        {"at": 20.0, "text": "IA, mostra o mar.", "action": {"kind": "broll", "seconds": 0}},
    ]
    moments = [
        {"ini": 4.8, "fim": 8.0, "texto": "os preços subiram"},
        {"ini": 21.0, "fim": 23.0, "texto": "olha isso"},
        {"ini": 40.0, "fim": 42.0, "texto": "fim"},
    ]
    vc.steer_moments(moments, commands, None)
    assert moments[0]["voz"] == "graphic" and moments[0]["texto"].startswith("mostra um gráfico")
    assert moments[0]["fim"] == 11.0
    assert moments[1]["voz"] == "broll" and "voz" not in moments[2]


class FakeProject:
    def __init__(self, folder):
        self.folder_path = folder


def test_rendered_scene3d_goes_on_the_media_layer_at_its_moment(tmp_path):
    video = tmp_path / "cache" / "astronaut-walking" / "scene.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"mp4")
    commands = [
        {"at": 12.0, "text": "IA, monta um astronauta.", "anchor": "",
         "action": {"kind": "scene3d", "brief": "astronaut", "seconds": 0}, "video": str(video)},
        {"at": 30.0, "text": "IA, monta um foguete.", "anchor": "",
         "action": {"kind": "scene3d", "brief": "rocket", "seconds": 4}},
    ]
    episode = tmp_path / "ep"
    episode.mkdir()
    (episode / "commands.json").write_text(json.dumps(commands))
    links = []
    items = vc.media_items(FakeProject(episode), lambda t: t - 2, lambda a, b: links.append(b),
                           tmp_path / "studio")
    assert items == [{"ini": 10.0, "fim": 10.0 + vc.DEFAULT_SECONDS,
                      "src": "assets/midia/scene3d_astronaut-walking.mp4", "tipo": "video",
                      "mov": "parado", "voz": True}]
    assert links[0].name == "scene3d_astronaut-walking.mp4"
    moments = [{"ini": 13.0, "fim": 15.0, "texto": "ele flutua"}]
    vc.steer_moments(moments, commands, None)
    assert moments[0]["voz"] == "broll"


def test_narration_over_an_insert_is_timed_from_its_start():
    words = speech("antes de tudo o astronauta anda devagar", start=9.0)
    over = vc.narration_over(words, 10.0, 1.0)
    texts = []
    for word in over:
        texts.append(word["p"])
    assert texts == ["o", "astronauta", "anda"] and over[0]["ini"] == 0.05
    assert vc.narration_over(words, None, 8.0) == []
