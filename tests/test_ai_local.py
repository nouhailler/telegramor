"""IA locale (Ollama) : client, recherche sémantique, assistant — serveur Ollama SIMULÉ.

Aucun appel réseau réel : un faux serveur reproduit l'API d'Ollama. Les
embeddings simulés regroupent des mots par « concept » pour vérifier qu'une
recherche par le sens retrouve des messages sans mot commun.
"""

from __future__ import annotations

import io
import json
import re
import urllib.error

import pytest

from database.search_engine import MODE_SEMANTIC, SearchEngine, SearchQuery
from services.assistant import NO_ANSWER, Assistant, keywords, parse_citations
from services.ollama_client import OllamaClient, OllamaError, is_local_url, validate_url
from services.personal_data import PersonalData
from services.semantic_search import OllamaSemanticProvider, provider_status

CONCEPTS = [
    {"italie", "florence", "sienne", "rome", "voyage", "vacances", "séjour"},
    {"train", "trains", "nuit", "billet", "transport", "réserve", "réserver"},
    {"appartement", "logement", "déménagement", "adresse", "maison", "installer"},
    {"noël", "fête", "fêtes", "famille", "réveillon"},
    {"photo", "matin", "souvenir", "pause"},
]


def fake_vector(text: str) -> list[float]:
    words = re.findall(r"\w+", text.lower())
    v = [0.01] * (len(CONCEPTS) + 1)
    for w in words:
        for i, c in enumerate(CONCEPTS):
            if w in c:
                v[i] += 1.0
    return v


class FakeOllama:
    def __init__(self, answer: str = "Le train de nuit a été choisi [2] et l'appartement réservé [3].",
                 models=("nomic-embed-text:latest", "qwen2.5:7b")) -> None:
        self.calls: list[tuple[str, dict | None]] = []
        self.answer = answer
        self.models = models
        self.down = False

    def __call__(self, req, timeout):
        if self.down:
            raise urllib.error.URLError("Connection refused")
        body = json.loads(req.data.decode()) if req.data else None
        path = req.full_url.split("11434", 1)[1]
        self.calls.append((req.full_url, body))
        if path == "/api/tags":
            data = {"models": [{"name": n, "size": 4_700_000_000, "details": {"parameter_size": "7.6B"}}
                               for n in self.models]}
        elif path == "/api/version":
            data = {"version": "0.5.0"}
        elif path == "/api/embed":
            if "embed" not in body["model"]:
                raise urllib.error.HTTPError(req.full_url, 400, "bad", {},
                                             io.BytesIO(b'{"error": "model does not support embeddings"}'))
            data = {"embeddings": [fake_vector(t) for t in body["input"]]}
        elif path == "/api/chat":
            if body["model"] not in self.models:
                raise urllib.error.HTTPError(req.full_url, 404, "nf", {},
                                             io.BytesIO(b'{"error": "model \\"x\\" not found"}'))
            data = {"message": {"role": "assistant", "content": self.answer},
                    "total_duration": 2_500_000_000, "load_duration": 1_000_000_000, "prompt_eval_count": 420,
                    "eval_count": 60, "eval_duration": 1_500_000_000}
        else:
            raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, io.BytesIO(b"{}"))

        class R(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        return R(json.dumps(data).encode())


@pytest.fixture
def ai(synthetic_lib):
    db, repo, convs = synthetic_lib
    fake = FakeOllama()
    client = OllamaClient("http://localhost:11434", opener=fake)
    provider = OllamaSemanticProvider(db, client, "nomic-embed-text:latest")
    return db, repo, convs, fake, client, provider


def test_client_models_errors_and_urls():
    fake = FakeOllama()
    c = OllamaClient(opener=fake)
    models = c.list_models()
    assert [m.name for m in models] == ["nomic-embed-text:latest", "qwen2.5:7b"]
    assert models[0].is_embedding and not models[1].is_embedding
    assert models[1].label() == "qwen2.5:7b (7.6B · 4,7 Go)"
    with pytest.raises(OllamaError, match="ne produit pas|embeddings"):
        c.embed("qwen2.5:7b", ["texte"])
    with pytest.raises(OllamaError, match="Modèle absent"):
        c.chat("inconnu", [{"role": "user", "content": "x"}])
    fake.down = True
    with pytest.raises(OllamaError, match="injoignable"):
        c.list_models()
    assert is_local_url("http://localhost:11434") and is_local_url("http://127.0.0.1:11434")
    assert is_local_url("http://[::1]:11434") and not is_local_url("http://192.168.1.20:11434")
    assert validate_url("") == "http://localhost:11434"
    with pytest.raises(OllamaError):
        validate_url("ftp://serveur")


def test_semantic_index_incremental_and_search(ai):
    db, repo, convs, fake, client, p = ai
    assert not p.is_ready() and p.pending_count() == p.eligible_count() > 0
    s = p.index_pending(progress=lambda i, n: i < 32)          # interruption après le premier lot
    assert s.indexed == p.indexed_count()
    s = p.index_pending()
    assert p.pending_count() == 0 and p.is_ready()
    assert "messages indexés" in provider_status(p)
    calls = len(fake.calls)
    assert p.index_pending().indexed == 0 and len(fake.calls) == calls   # rien à refaire
    # préfixes de tâche du modèle nomic
    assert all(t.startswith("search_document: ") for url, b in fake.calls if b and "input" in b
               for t in b["input"])
    hits = p.search("Où parlait-on de déménagement ?", 5)
    texts = [db.conn.execute("SELECT text FROM messages WHERE id = ?", (pk,)).fetchone()[0] for pk, _ in hits]
    assert "appartement" in texts[0]                          # aucun mot commun avec la requête
    assert fake.calls[-1][1]["input"][0].startswith("search_query: ")
    # branchement sur le moteur : filtres, doublons et pagination habituels
    eng = SearchEngine(db)
    eng.semantic = p
    page = eng.search(SearchQuery("logement", mode=MODE_SEMANTIC, conversation_ids=[convs["Voyage en Italie"].id]))
    assert page.hits and "appartement" in page.hits[0].snippet_html
    # tous les appels vont au serveur local configuré
    assert all(url.startswith("http://localhost:11434/") for url, _ in fake.calls)


def test_semantic_model_change_and_reimport(ai, tmp_path):
    db, repo, convs, fake, client, p = ai
    p.index_pending()
    other = OllamaSemanticProvider(db, client, "mxbai-embed-large")
    assert not other.is_ready() and other.other_models() == ["nomic-embed-text:latest"]
    other.clear()                                              # supprime l'index de l'ancien modèle
    assert p.indexed_count() == 0
    # la suppression d'une archive supprime ses vecteurs (cascade)
    other.index_pending()
    n = other.indexed_count()
    arch = next(a for a in repo.list_archives() if a.name == "ExportFamille")
    repo.delete_archive(arch.id)
    assert other.indexed_count() < n


def test_assistant_answer_with_verifiable_sources(ai):
    db, repo, convs, fake, client, p = ai
    PersonalData(db).set_note(convs["Voyage en Italie"].id, 2, "NOTE-PRIVEE")
    asst = Assistant(db, repo, client, "qwen2.5:7b")
    ans = asst.ask("Quel moyen de transport pour Florence ?")
    assert ans.retrieval == "plein texte" and ans.sources
    n = len(ans.sources)
    assert ans.cited == [c for c in (2, 3) if c <= n] and ans.invalid == [c for c in (2, 3) if c > n]
    assert all(s.seq is not None and s.conversation_name for s in ans.cited_sources())
    sent = json.dumps([b for _, b in fake.calls if b], ensure_ascii=False)
    assert "NOTE-PRIVEE" not in sent                           # les notes ne partent jamais
    system = fake.calls[-1][1]["messages"][0]["content"]
    assert "N'invente" in system and "[n]" in system
    # avec l'index sémantique, la sélection se fait aussi par le sens
    p.index_pending()
    asst.engine.semantic = p
    ans2 = asst.ask("Où allions-nous loger ?")
    assert ans2.retrieval.startswith("sémantique")
    assert any("appartement" in s.text for s in ans2.sources)


def test_assistant_flags_invalid_citations_and_missing_info(ai):
    db, repo, convs, fake, client, p = ai
    fake.answer = "Selon [1] et [42], rien de plus."
    asst = Assistant(db, repo, client, "qwen2.5:7b")
    ans = asst.ask("train Florence")
    assert ans.cited == [1] and ans.invalid == [42]
    empty = asst.ask("zzzz qqqq")
    assert empty.insufficient and NO_ANSWER in empty.text and not empty.sources
    fake.answer = NO_ANSWER
    assert asst.ask("train").insufficient


def test_assistant_summary_of_period(ai):
    db, repo, convs, fake, client, p = ai
    fake.answer = "- Départ en train de nuit [2]\n- Appartement réservé [4]"
    asst = Assistant(db, repo, client, "qwen2.5:7b")
    ans = asst.summarize(convs["Voyage en Italie"].id, "2025-05-01", "2025-05-31", topic="logistique")
    assert ans.retrieval == "conversation" and len(ans.sources) == 5 and ans.cited == [2, 4]
    prompt = fake.calls[-1][1]["messages"][1]["content"]
    assert "logistique" in prompt and "[1]" in prompt
    none = asst.summarize(convs["Voyage en Italie"].id, "2030-01-01", "2030-12-31")
    assert none.insufficient


def test_keywords_and_citations_helpers():
    assert keywords("Quand avons-nous parlé du déménagement à Lyon ?") == ["déménagement", "Lyon"]
    assert parse_citations("voir [1], [2; 3] et [9]", 3) == ([1, 2, 3], [9])


def test_benchmark_report_and_tuning(ai):
    from services.ai_benchmark import report_text, run_benchmark
    db, repo, convs, fake, client, provider = ai
    steps = []
    r = run_benchmark(db, client, "nomic-embed-text:latest", "qwen2.5:7b", batch=8, num_ctx=4096,
                      progress=steps.append)
    assert not r.errors and r.server_version == "0.5.0"
    assert r.embed_texts == 8 and r.embed_per_second > 0 and r.pending == provider.pending_count()
    assert r.tokens_per_second == pytest.approx(40.0) and r.prompt_tokens == 420
    chat = [b for u, b in fake.calls if u.endswith("/api/chat")][-1]
    assert chat["options"]["num_ctx"] == 4096
    text = report_text(r)
    assert "Recommandations" in text and "40,0 jetons/s" in text and r.suggestions
    assert provider.indexed_count() == 0          # la mesure n'écrit rien dans la bibliothèque
    # Réglages avancés : taille de lot et volume d'extraits
    small = OllamaSemanticProvider(db, client, "nomic-embed-text:latest", batch=2)
    n_before = sum(1 for u, _ in fake.calls if u.endswith("/api/embed"))
    small.index_pending()
    n_embed = sum(1 for u, _ in fake.calls if u.endswith("/api/embed")) - n_before
    assert n_embed == -(-small.indexed_count() // 2)
    asst = Assistant(db, repo, client, "qwen2.5:7b", context_chars=1000, num_ctx=2048)
    sources, _ = asst.retrieve("train de nuit pour Florence")
    assert sum(len(s.text) for s in sources) <= 1000 or len(sources) == 1
    asst.ask("train de nuit pour Florence")
    assert [b for u, b in fake.calls if u.endswith("/api/chat")][-1]["options"]["num_ctx"] == 2048
    fake.down = True
    r2 = run_benchmark(db, client, "nomic-embed-text:latest", "qwen2.5:7b")
    assert r2.errors and "ollama serve" in report_text(r2)


def test_timeline_events_sources_and_format(ai):
    from services.assistant import parse_timeline
    db, repo, convs, fake, client, provider = ai
    voyage = convs["Voyage en Italie"].id
    fake.answer = ("Chronologie :\n- 2025-07-07 | Arrivée à Florence | [6]\n"
                   "2025-05-12 | Choix du train de nuit | [2][3]\n2025-08-01 | Retour inventé | [42]\n"
                   "2025-09 | Bilan | \nphrase libre sans date")
    asst = Assistant(db, repo, client, "qwen2.5:7b")
    res = asst.timeline(voyage)
    assert res.retrieval == "conversation" and len(res.sources) >= 6
    assert [e.date for e in res.events] == ["2025-05-12", "2025-07-07", "2025-08-01", "2025-09"]
    assert res.events[0].cited == [2, 3] and res.events[2].invalid == [42] and not res.events[2].sourced
    assert not res.events[3].sourced and not res.unparsed
    prompt = [b for u, b in fake.calls if u.endswith("/api/chat")][-1]["messages"][1]["content"]
    assert "AAAA-MM-JJ | description courte | [n]" in prompt
    # Sans conversation : un sujet est nécessaire, la sélection se fait localement
    with pytest.raises(ValueError):
        asst.timeline(None)
    res2 = asst.timeline(None, topic="voyage en Italie")
    assert res2.retrieval in ("plein texte", "sémantique", "sémantique + plein texte")
    fake.answer = "Je ne sais pas faire de liste."
    assert asst.timeline(voyage).unparsed
    fake.answer = NO_ANSWER
    r3 = asst.timeline(voyage)
    assert not r3.events and not r3.unparsed
    assert parse_timeline("**2025-01-02** : Réunion [1]", 1)[0].label == "Réunion"
