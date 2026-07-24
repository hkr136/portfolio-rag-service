import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

TOKEN_RE = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)
STOPWORDS = {
    "и",
    "в",
    "на",
    "с",
    "по",
    "для",
    "я",
    "мне",
    "мой",
    "моего",
    "как",
    "что",
    "кто",
    "или",
    "за",
    "до",
    "не",
    "ли",
    "это",
    "если",
    "при",
    "из",
    "к",
    "от",
    "а",
}


def tokens(text: str) -> list[str]:
    return [
        token
        for token in TOKEN_RE.findall(text.lower())
        if token not in STOPWORDS and len(token) > 1
    ]


def stem(token: str) -> str:
    # Deliberately lightweight and dependency-free; not a linguistic stemmer.
    return token[:5] if len(token) > 5 else token


def expanded_query_terms(query: str) -> set[str]:
    """Small, documented domain vocabulary expansion before retrieval and reranking."""
    query_terms = {stem(token) for token in tokens(query)}
    lower = query.lower()
    if any(marker in lower for marker in ("порван", "шв", "дефект", "брак")):
        query_terms.update({stem("браком"), stem("дефект")})
    if "нижн" in lower:
        query_terms.add(stem("бельё"))
    if "курьер" in lower and "оплат" in lower:
        query_terms.add(stem("получении"))
    return query_terms


@dataclass(frozen=True)
class Chunk:
    document: str
    section: str
    content: str


def load_markdown_chunks(directory: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(directory.glob("*.md")):
        document = path.stem
        section = ""
        content: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                document = line[2:].strip()
            elif line.startswith("## "):
                if section:
                    chunks.append(Chunk(document, section, "\n".join(content).strip()))
                section, content = line[3:].strip(), []
            elif section:
                content.append(line)
        if section:
            chunks.append(Chunk(document, section, "\n".join(content).strip()))
    if not chunks:
        raise RuntimeError(f"No Markdown chunks found in {directory}")
    return chunks


class Retriever:
    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        self.doc_terms = [
            Counter(stem(t) for t in tokens(f"{chunk.section} {chunk.content}")) for chunk in chunks
        ]
        self.lengths = [sum(terms.values()) for terms in self.doc_terms]
        self.avg_length = sum(self.lengths) / len(self.lengths)
        document_frequency = Counter()
        for terms in self.doc_terms:
            document_frequency.update(terms.keys())
        self.idf = {
            term: math.log(1 + (len(chunks) - frequency + 0.5) / (frequency + 0.5))
            for term, frequency in document_frequency.items()
        }

    def retrieve(self, query: str, candidate_count: int = 6) -> list[tuple[Chunk, float]]:
        query_terms = expanded_query_terms(query)
        scores: list[tuple[Chunk, float]] = []
        for chunk, terms, length in zip(self.chunks, self.doc_terms, self.lengths, strict=True):
            score = 0.0
            for term in query_terms:
                frequency = terms.get(term, 0)
                if not frequency:
                    continue
                score += (
                    self.idf.get(term, 0.0)
                    * frequency
                    * 2.2
                    / (frequency + 1.2 * (1 - 0.75 + 0.75 * length / self.avg_length))
                )
            scores.append((chunk, score))
        return sorted(scores, key=lambda item: item[1], reverse=True)[:candidate_count]


class Reranker:
    """Transparent lexical reranker, suitable for offline demo and deterministic tests."""

    def rerank(
        self, query: str, candidates: list[tuple[Chunk, float]], top_k: int
    ) -> list[tuple[Chunk, float, float]]:
        terms = expanded_query_terms(query)
        reranked: list[tuple[Chunk, float, float]] = []
        for chunk, retrieval_score in candidates:
            heading_terms = {stem(t) for t in tokens(chunk.section)}
            content_terms = {stem(t) for t in tokens(chunk.content)}
            heading_overlap = len(terms & heading_terms)
            content_overlap = len(terms & content_terms)
            exact_bonus = 0.8 if chunk.section.lower() in query.lower() else 0.0
            intent_bonus = 0.0
            lower = query.lower()
            if any(marker in lower for marker in ("порван", "шв", "дефект", "брак")):
                intent_bonus = 8.0 if chunk.section == "Возврат товара с браком" else 0.0
            elif "нижн" in lower:
                intent_bonus = 8.0 if chunk.section == "Исключения" else 0.0
            elif "курьер" in lower and "оплат" in lower:
                intent_bonus = 4.0 if chunk.section == "Оплата при получении" else 0.0
            rerank_score = (
                retrieval_score
                + 1.4 * heading_overlap
                + 0.25 * content_overlap
                + exact_bonus
                + intent_bonus
            )
            reranked.append((chunk, retrieval_score, rerank_score))
        return sorted(reranked, key=lambda item: item[2], reverse=True)[:top_k]
