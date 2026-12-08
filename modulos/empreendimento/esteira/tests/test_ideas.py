from esteira import ideas
from esteira.ideas import Judgement


def idea(title, opportunity=1.0, score=3.0):
    return {"title": title, "promise": "p", "hook": "h", "opportunity": opportunity, "score": score}


def test_deduplicate_drops_repeats_and_existing_titles(monkeypatch):
    monkeypatch.setattr(ideas.embeddings, "available", lambda: False)
    rows = [
        idea("Onde guardar a reserva de emergência em 2027", 5),
        idea("Onde guardar a reserva de emergência em 2027?", 4),
        idea("Por que 97% dos day traders perdem dinheiro", 3),
        idea("Cartão de crédito: o rotativo explicado pela ciência", 2),
    ]
    kept = ideas.deduplicate(rows, ["Por que 97% dos day traders perdem dinheiro"])
    titles = [row["title"] for row in kept]
    assert titles == [
        "Onde guardar a reserva de emergência em 2027",
        "Cartão de crédito: o rotativo explicado pela ciência",
    ]


def test_rubric_weights():
    judgement = Judgement(feedback="ok", value=5, hook=3, evidence=5, fit=4, novelty=2)
    assert ideas.rubric_score(judgement) == 4.1


def test_only_consistent_pairwise_wins_count(monkeypatch):
    answers = iter(["A", "B", "A", "A"])
    monkeypatch.setattr(ideas, "prefers", lambda first, second, brief: next(answers))
    assert ideas.consistent_winner(idea("x"), idea("y"), "") == 0
    assert ideas.consistent_winner(idea("x"), idea("y"), "") is None


def test_swiss_rounds_rank_by_wins(monkeypatch):
    def better(first, second, brief):
        return 0 if first["title"] < second["title"] else 1

    monkeypatch.setattr(ideas, "consistent_winner", better)
    shortlist = [idea("d", score=4), idea("a", score=1), idea("c", score=3), idea("b", score=2)]
    ranked = ideas.swiss_rounds(shortlist, "", rounds=3)
    assert ranked[0]["title"] == "a"
