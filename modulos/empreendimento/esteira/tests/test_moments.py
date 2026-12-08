from esteira import media, moments

ROWS = [
    {"inicio": 0.0, "fim": 3.0, "descricao": "city skyline at night"},
    {"inicio": 3.0, "fim": 6.0, "descricao": "credit card on a table"},
    {"inicio": 6.0, "fim": 9.0, "descricao": "hand paying with credit card"},
    {"inicio": 9.0, "fim": 12.0, "descricao": "blurry black frame with logo"},
]
VECTORS = {
    "city skyline at night": [1, 0],
    "credit card on a table": [0, 1],
    "hand paying with credit card": [0.1, 0.99],
    "blurry black frame with logo": [0, 1],
}


def fake_vectors(texts, prefix=None):
    found = []
    for text in texts:
        found.append(VECTORS.get(text, [0, 1]))
    return found


def setup(monkeypatch, rows=ROWS):
    monkeypatch.setattr(moments.library, "moments", lambda mid: rows)
    monkeypatch.setattr(moments.embeddings, "available", lambda: True)
    monkeypatch.setattr(moments.embeddings, "vectors", fake_vectors)


def test_windows_cover_the_clip():
    assert moments.windows(10) == [(0.0, 3.0), (2.33, 5.33), (4.67, 7.67), (7.0, 10.0)]
    assert moments.windows(5.7) == [(0.0, 3.0), (2.7, 5.7)]
    assert moments.windows(2.5) == [(0.0, 2.5)]
    assert len(moments.windows(120)) == moments.MAX_WINDOWS
    assert moments.windows(0) == []


def test_best_start_finds_the_matching_run_and_skips_unusable(monkeypatch):
    setup(monkeypatch)
    assert moments.best_start("v1", "credit card interest", 6, 12) == 3.0


def test_best_start_keeps_room_for_the_scene(monkeypatch):
    rows = [
        {"inicio": 0.0, "fim": 3.0, "descricao": "city skyline at night"},
        {"inicio": 3.0, "fim": 6.0, "descricao": "credit card on a table"},
    ]
    setup(monkeypatch, rows)
    assert moments.best_start("v1", "card", 3, 6) == 2.0
    assert moments.best_start("v1", "card", 8, 6) is None


def test_normalize_video_uses_the_chosen_start(monkeypatch):
    calls = []
    monkeypatch.setattr(media, "duration_media", lambda path: 20.0)
    monkeypatch.setattr(media, "_ffmpeg", lambda *args: calls.append(args))
    media.normalize_video("in.mp4", "out.mp4", 1920, 1080, 30, 4, start=9.5)
    assert calls[0][:4] == ("-ss", "9.50", "-i", "in.mp4")
    media.normalize_video("in.mp4", "out.mp4", 1920, 1080, 30, 4)
    assert calls[1][:2] == ("-ss", "1.00")
