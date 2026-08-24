import logging
import os
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Any
import chromadb
from chromadb.utils import embedding_functions

from precedent.models import (
    PrecedentRecord,
    MatchResult,
    CheckResult,
    Decision,
    Severity,
    SourceType,
)
from precedent.security import sanitize_file_path, truncate_diff, redact_secrets

logger = logging.getLogger("precedent.store")


class PrecedentStore:
    """Vector store and metadata search backed by ChromaDB."""

    def __init__(
        self,
        db_dir: Path = Path(".precedent/chroma"),
        collection_name: str = "precedent_records",
        embedding_model_name: str = "all-MiniLM-L6-v2",
    ):
        self.db_dir = db_dir
        self.db_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize persistent ChromaDB client
        self.client = chromadb.PersistentClient(path=str(self.db_dir))
        
        # Use sentence-transformers embedding function
        self.ef = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=embedding_model_name
        )
        
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            embedding_function=self.ef,
            metadata={"hnsw:space": "cosine"},
        )

    def add_records(self, records: List[PrecedentRecord]) -> int:
        """Upsert PrecedentRecord items into ChromaDB."""
        if not records:
            return 0

        ids = [r.id for r in records]
        documents = [r.content for r in records]
        metadatas = [r.to_metadata() for r in records]

        self.collection.upsert(
            ids=ids,
            documents=documents,
            metadatas=metadatas,
        )
        return len(records)

    def _metadata_to_record(self, doc_id: str, doc_content: str, meta: Dict[str, Any]) -> PrecedentRecord:
        affected = meta.get("affected_files", "")
        affected_files = [f.strip() for f in affected.split(",") if f.strip()] if affected else []
        
        sev_str = meta.get("severity", "")
        severity = Severity(sev_str) if sev_str in Severity.__members__.values() else None

        return PrecedentRecord(
            id=doc_id,
            entity_path=meta.get("entity_path", "*"),
            source_type=SourceType(meta.get("source_type", "incident")),
            source_id=meta.get("source_id", ""),
            title=meta.get("title", ""),
            summary=meta.get("summary", ""),
            severity=severity,
            affected_files=affected_files,
            content=doc_content,
        )

    def check_file_edit(
        self,
        file_path: str,
        diff_text: str = "",
        similarity_threshold: float = 0.50,
        top_k: int = 5,
    ) -> CheckResult:
        """Two-tier precedent check:
        Tier 1: Exact entity_path match (file path listed in affected_files).
        Tier 2: Semantic vector search using file_path + diff_text.
        
        Policy: ASK by default (REQUIRE_CONFIRM). No automatic BLOCK in v1.
        """
        # Security sanitization
        norm_path = sanitize_file_path(file_path)
        safe_diff = truncate_diff(redact_secrets(diff_text))
        
        matches: List[MatchResult] = []
        seen_ids = set()

        # --- Tier 1: Exact entity_path Metadata Match ---
        try:
            exact_results = self.collection.get(
                where={"entity_path": norm_path},
                include=["documents", "metadatas"],
            )
            if exact_results and exact_results.get("ids"):
                for doc_id, doc_content, meta in zip(
                    exact_results["ids"],
                    exact_results["documents"],
                    exact_results["metadatas"],
                ):
                    record = self._metadata_to_record(doc_id, doc_content, meta)
                    matches.append(MatchResult(record=record, score=1.0, is_exact_path_match=True))
                    seen_ids.add(doc_id)
        except Exception as e:
            logger.warning("Exact path query error: %s", e)

        # --- Tier 2: Vector Semantic Query ---
        query_str = f"File: {norm_path}\nDiff:\n{safe_diff}" if safe_diff else f"File: {norm_path}"
        try:
            vec_results = self.collection.query(
                query_texts=[query_str],
                n_results=top_k,
                include=["documents", "metadatas", "distances"],
            )

            if vec_results and vec_results.get("ids") and vec_results["ids"][0]:
                for doc_id, doc_content, meta, dist in zip(
                    vec_results["ids"][0],
                    vec_results["documents"][0],
                    vec_results["metadatas"][0],
                    vec_results["distances"][0],
                ):
                    if doc_id in seen_ids:
                        continue
                    
                    # Cosine distance to raw similarity score (un-clamped for full continuous distribution)
                    sim_score = 1.0 - dist
                    record = self._metadata_to_record(doc_id, doc_content, meta)
                    matches.append(MatchResult(record=record, score=sim_score, is_exact_path_match=False))
                    seen_ids.add(doc_id)
        except Exception as e:
            logger.warning("Vector query error: %s", e)

        # --- Deterministic Decision Logic (REQUIRE_CONFIRM when matched) ---
        has_exact = any(m.is_exact_path_match for m in matches)
        top_score = max([m.score for m in matches], default=0.0)

        # Flagged if exact entity path match exists or top similarity score meets threshold
        if has_exact or (top_score >= similarity_threshold):
            decision = Decision.REQUIRE_CONFIRM
        else:
            decision = Decision.ALLOW

        # Generate citations list
        citations = []
        for m in matches:
            if m.is_exact_path_match or m.score >= similarity_threshold:
                citations.append(
                    f"[{m.record.source_type.value.upper()}:{m.record.source_id}] {m.record.title} (Severity: {m.record.severity.value if m.record.severity else 'N/A'})"
                )

        return CheckResult(
            decision=decision,
            exact_match=has_exact,
            top_score=top_score,
            matches=matches,
            citations=list(dict.fromkeys(citations)),
        )
