from esteira import research
from esteira.research import Answer, Finding, Question

CHUNK = ("Households that received the cash transfer increased savings by 12.5% after one year. "
         "The effect was measured in rural Kenya.")


SENTENCE = CHUNK.split(". ")[0] + "."


def finding(chunk, evidence):
    return Finding(chunk=chunk, evidence=evidence, pt="tradução", finding="achado", kind="result")


def test_only_findings_quoted_from_their_chunk_are_kept():
    chunks = [{"source": 0, "page": 1, "text": "Unrelated text about methods."},
              {"source": 0, "page": 2, "text": CHUNK}]
    answer = Answer(answered=True, findings=[
        finding(1, SENTENCE),
        finding(0, SENTENCE),
        finding(1, "Savings doubled among urban workers in Brazil during the pandemic years."),
    ])
    kept = research.grounded_findings(answer, [0, 1], chunks)
    assert len(kept) == 1 and kept[0][1]["page"] == 2
    out_of_range = Answer(answered=True, findings=[finding(5, "anything")])
    assert research.grounded_findings(out_of_range, [0, 1], chunks) == []


def test_sources_are_gathered_round_robin(monkeypatch):
    works = {"a": [{"doi": "d1"}, {"doi": "d2"}], "b": [{"doi": "d1"}, {"doi": "d3"}]}
    monkeypatch.setattr(research, "find_works", lambda search, topic: works[search])
    monkeypatch.setattr(research.scriptwriter, "open_source", lambda work: {"doi": work["doi"]})
    monkeypatch.setattr(research, "MAX_SOURCES", 3)
    sources = research.gather_sources(["a", "b"])
    assert [s["doi"] for s in sources] == ["d1", "d2", "d3"]


def test_lexical_fallback_when_no_embeddings():
    chunks = [{"source": 0, "page": 1, "text": "Debt levels in Brazil rose."},
              {"source": 0, "page": 2, "text": CHUNK}]
    question = Question(perspective="magnitude", question="Quanto aumenta a poupança?",
                        search="cash transfer savings")
    assert research.closest(question, chunks, None)[0] == 1


def test_works_with_pdf_link_come_first(monkeypatch):
    works = [{"doi": "a", "cited_by_count": 9},
             {"doi": "b", "cited_by_count": 9, "best_oa_location": {"pdf_url": "x.pdf"}},
             {"doi": "c", "cited_by_count": 1, "best_oa_location": {"pdf_url": "y.pdf"}}]
    monkeypatch.setattr(research.scriptwriter, "_openalex", lambda params: works)
    assert [w["doi"] for w in research.find_works("q")] == ["b", "a"]


def test_off_topic_titles_are_dropped(monkeypatch):
    works = [{"title": "vacuum bubbles in cosmology"}, {"title": "ebullism in decompression"}]
    table = {"vacuum bubbles in cosmology": [1, 0], "ebullism in decompression": [0.6, 0.8]}

    def vectors(texts, prefix=None):
        found = []
        for text in texts:
            found.append(table.get(text, [0, 1]))
        return found

    monkeypatch.setattr(research.embeddings, "available", lambda: True)
    monkeypatch.setattr(research.embeddings, "vectors", vectors)
    kept = research.relevant_titles(works, "corpo no vácuo", "ebullism")
    assert kept == [works[1]]
