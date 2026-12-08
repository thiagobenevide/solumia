from esteira import audience
from esteira.audience import Facet, Facets


def item(question, weight=1.0, kind="query"):
    return {"kind": kind, "text": question, "question": question, "pain": "", "weight": weight}


def test_lexical_clusters_group_same_question(monkeypatch):
    monkeypatch.setattr(audience.embeddings, "available", lambda: False)
    items = [
        item("onde guardar a reserva de emergência", 2.0),
        item("onde guardar reserva de emergência hoje", 1.5),
        item("quanto rende o cdb do banco digital", 1.0),
    ]
    clusters = audience.cluster(items)
    sizes = sorted(len(group["members"]) for group in clusters)
    assert sizes == [1, 2]


def test_facets_keep_only_relevant_items(monkeypatch):
    batch = [
        {"kind": "comment", "text": "ótimo vídeo"},
        {"kind": "query", "text": "reserva de emergência nubank"},
    ]
    answer = Facets(
        items=[
            Facet(id=0, relevant=False),
            Facet(
                id=1,
                relevant=True,
                question="banco digital serve para a reserva?",
                pain="medo de perder",
                intent="decide",
            ),
            Facet(id=9, relevant=True, question="fora do lote"),
        ]
    )
    monkeypatch.setattr(audience.local, "ask", lambda *args, **kwargs: answer)
    audience.facet_batch(batch, "finanças")
    assert "question" not in batch[0] and batch[1]["intent"] == "decide"


def test_score_rewards_demand_and_interest_and_penalizes_coverage():
    open_gap = {"demand": 10, "interest": 100000, "coverage": 0}
    crowded = {"demand": 10, "interest": 100000, "coverage": 4}
    assert audience.score(open_gap) == 50.0 and audience.score(crowded) == 10.0
    assert audience.median([5, 1, 3, 2]) == 2.5


def test_named_duplicates_are_merged(monkeypatch):
    monkeypatch.setattr(audience.embeddings, "available", lambda: False)
    rows = [
        {
            "label": "Reserva",
            "question": "onde investir a reserva de emergência",
            "demand": 10,
            "size": 5,
            "examples": [],
        },
        {
            "label": "Reserva",
            "question": "onde investir a reserva de emergência?",
            "demand": 4,
            "size": 2,
            "examples": [],
        },
        {"label": "CDB", "question": "quanto rende o cdb", "demand": 3, "size": 1, "examples": []},
    ]
    merged = audience.merge_duplicates(rows)
    assert len(merged) == 2 and merged[0]["demand"] == 14 and merged[0]["size"] == 7


def test_coverage_counts_titles_answering_the_question(monkeypatch):
    monkeypatch.setattr(audience.embeddings, "available", lambda: False)
    videos = [{"title": "Onde investir a reserva de emergência"}, {"title": "Receita de bolo"}]
    assert audience.coverage("onde investir a reserva de emergência?", videos) == 1
