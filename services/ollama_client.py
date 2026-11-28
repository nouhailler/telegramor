"""Client minimal de l'API Ollama (moteur d'IA exécuté localement).

Telegramor n'utilise AUCUN service d'IA en ligne : les textes ne sont envoyés
qu'au serveur Ollama configuré, par défaut sur cet ordinateur
(http://localhost:11434). Aucun modèle n'est téléchargé par l'application ;
l'utilisateur installe lui-même Ollama et ses modèles.

Bibliothèque standard uniquement (urllib) : aucune dépendance ajoutée.
"""

from __future__ import annotations

import ipaddress
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

DEFAULT_URL = "http://localhost:11434"
EMBED_HINTS = ("embed", "bge", "minilm", "e5-", "gte", "nomic-bert", "bert")


class OllamaError(Exception):
    """Ollama injoignable, modèle absent ou réponse inattendue (message lisible)."""


@dataclass
class OllamaModel:
    name: str
    size: int = 0                    # octets sur le disque
    family: str = ""
    parameters: str = ""             # ex. « 8.0B »

    @property
    def is_embedding(self) -> bool:
        key = f"{self.name} {self.family}".lower()
        return any(h in key for h in EMBED_HINTS)

    def label(self) -> str:
        size = f"{self.size / 1e9:.1f} Go".replace(".", ",") if self.size else ""
        extra = " · ".join(x for x in (self.parameters, size) if x)
        return f"{self.name}" + (f" ({extra})" if extra else "")


def is_local_url(url: str) -> bool:
    """Vrai si le serveur est sur cet ordinateur (boucle locale)."""
    host = (urlparse(url).hostname or "").lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_url(url: str) -> str:
    url = (url or "").strip().rstrip("/") or DEFAULT_URL
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise OllamaError("Adresse invalide : attendu par exemple http://localhost:11434")
    return url


class OllamaClient:
    def __init__(self, base_url: str = DEFAULT_URL, timeout: float = 120.0, opener=None) -> None:
        self.base_url = validate_url(base_url)
        self.timeout = timeout
        self._opener = opener
        self.last_stats: dict = {}       # mesures renvoyées par Ollama pour le dernier chat

    def _open(self, req, timeout):
        return (self._opener or urllib.request.urlopen)(req, timeout=timeout)

    def _request(self, path: str, payload: dict | None = None, timeout: float | None = None) -> dict:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base_url + path, data=data, method="GET" if data is None else "POST",
                                     headers={"Content-Type": "application/json", "User-Agent": "Telegramor"})
        try:
            with self._open(req, timeout=timeout or self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = json.loads(exc.read().decode("utf-8")).get("error", "")
            except Exception:
                pass
            if exc.code == 404 and "model" in detail.lower():
                raise OllamaError(f"Modèle absent du serveur Ollama : {detail}. "
                                  "Installez-le avec « ollama pull NOM ».") from exc
            raise OllamaError(f"Erreur du serveur Ollama ({exc.code}) : {detail or exc.reason}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise OllamaError(f"Ollama est injoignable à l'adresse {self.base_url}. Vérifiez qu'il est installé "
                              f"et lancé (« ollama serve »). Détail : {getattr(exc, 'reason', exc)}") from exc
        except json.JSONDecodeError as exc:
            raise OllamaError("Réponse inattendue du serveur Ollama.") from exc

    def version(self) -> str:
        return str(self._request("/api/version", timeout=5).get("version", ""))

    def list_models(self) -> list[OllamaModel]:
        data = self._request("/api/tags", timeout=10)
        out = []
        for m in data.get("models", []):
            d = m.get("details") or {}
            out.append(OllamaModel(str(m.get("name") or m.get("model") or ""), int(m.get("size") or 0),
                                   str(d.get("family") or ""), str(d.get("parameter_size") or "")))
        return sorted((m for m in out if m.name), key=lambda m: m.name)

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        data = self._request("/api/embed", {"model": model, "input": texts, "truncate": True})
        vectors = data.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise OllamaError(f"Le modèle « {model} » ne produit pas d'embeddings (choisissez un modèle "
                              "d'embeddings, par exemple nomic-embed-text).")
        return vectors

    def chat(self, model: str, messages: list[dict], temperature: float = 0.2, num_ctx: int = 8192) -> str:
        data = self._request("/api/chat", {"model": model, "messages": messages, "stream": False,
                                           "options": {"temperature": temperature, "num_ctx": num_ctx}})
        content = (data.get("message") or {}).get("content")
        self.last_stats = {k: data[k] for k in ("total_duration", "load_duration", "prompt_eval_count",
                                                 "prompt_eval_duration", "eval_count", "eval_duration")
                           if isinstance(data.get(k), (int, float))}
        if not isinstance(content, str):
            raise OllamaError("Réponse inattendue du modèle.")
        return content.strip()
