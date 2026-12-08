from esteira import policy
from esteira.policy import TextReview, TextViolation

SEGMENTS = [
    {"where": "title", "text": "Ganhe 30% ao mês com este método garantido"},
    {"where": "line 1", "text": "Neste vídeo eu mostro o que os estudos dizem sobre poupar."},
]


def violation(line, quote, severity="high"):
    return TextViolation(line=line, category="P7", severity=severity, quote=quote,
                         reason="guaranteed returns", fix="tirar a promessa")


def test_only_quotes_found_in_their_line_count(monkeypatch):
    answer = TextReview(violations=[
        violation(0, "30% ao mês com este método garantido"),
        violation(1, "30% ao mês com este método garantido"),
        violation(7, "anything"),
    ])
    monkeypatch.setattr(policy.local, "ask", lambda *args, **kwargs: answer)
    found = policy.review_batch(SEGMENTS)
    assert len(found) == 1 and found[0]["where"] == "title"


def test_report_counts_and_annotation(tmp_path, monkeypatch):
    monkeypatch.setattr(policy, "OUTPUT", tmp_path / "out")
    item = violation(1, "x", "medium").model_dump()
    item.update(where="line 1", text=SEGMENTS[1]["text"])
    report = policy.save("ep", [item], [])
    assert report["summary"] == {"high": 0, "medium": 1, "low": 0}
    script = tmp_path / "s.md"
    script.write_text('## Parte 1 — A\n\n**Passo 1**\n"' + SEGMENTS[1]["text"] + '"\n')
    policy.annotate(script, report)
    policy.annotate(script, report)
    assert script.read_text().count(policy.ANNOTATION) == 1


def test_bench_cases_are_balanced():
    cases = policy.load_cases()
    violations = [case for case in cases if case["violation"]]
    assert len(cases) == 100 and len(violations) == 50


def test_bench_scores():
    cases = [{"violation": True}, {"violation": True}, {"violation": False}, {"violation": False}]
    scores = policy.bench_scores(cases, {0: ["low"], 2: ["medium"], 3: ["low"]})
    assert scores["recall"] == 0.5 and scores["false_alarm_rate"] == 0.5
