"""4-Stage Anti-Fragmentation Entity Canonicalizer with strict identifier-mismatch guard."""

from __future__ import annotations

import logging
import re
import sqlite3
import uuid
from typing import Optional

import numpy as np
from rapidfuzz import fuzz

from app.config import revision_config
from app.db import Database
from app.ml.embeddings import EmbeddingModel

logger = logging.getLogger(__name__)

# Discriminating environment, region, tier, and directional tokens that must never be conflated.
_ENV_CANONICAL_MAP: dict[str, str] = {
    "prod": "env:prod",
    "production": "env:prod",
    "staging": "env:staging",
    "stage": "env:staging",
    "stg": "env:staging",
    "dev": "env:dev",
    "development": "env:dev",
    "qa": "env:qa",
    "test": "env:test",
    "testing": "env:test",
    "canary": "env:canary",
    "sandbox": "env:sandbox",
    "uat": "env:uat",
    "primary": "role:primary",
    "secondary": "role:secondary",
    "replica": "role:replica",
    "master": "role:master",
    "slave": "role:slave",
    "blue": "color:blue",
    "green": "color:green",
    "alpha": "greek:alpha",
    "beta": "greek:beta",
    "gamma": "greek:gamma",
    "east": "dir:east",
    "west": "dir:west",
    "north": "dir:north",
    "south": "dir:south",
    "central": "dir:central",
    "eu": "geo:eu",
    "us": "geo:us",
    "ap": "geo:ap",
    "apac": "geo:ap",
    "emea": "geo:eu",
    "na": "geo:na",
}

# Precompiled regexes
_VERSION_OR_DIGIT_RE = re.compile(r"^(?:v?\d+(?:\.\d+)*|[a-z]*\d+[a-z0-9.\-]*)$")
_SINGLE_LETTER_RE = re.compile(r"^[a-z]$")
_MULTI_SPACE_RE = re.compile(r"\s+")
_NON_ALNUM_KEEP_DOT_RE = re.compile(r"[^a-z0-9.\s]+")


def normalize_lexical(name: str) -> str:
    """Stage 1 lexical normalization: lowercase, unify separators, strip stray punctuation.

    Examples:
        'server-a'   -> 'server a'
        'Server_A'   -> 'server a'
        'Server A'   -> 'server a'
        'Python 3.12' -> 'python 3.12'
        'eu-west-1'  -> 'eu west 1'
    """
    s = name.strip().lower()
    # Replace common entity separators with spaces
    s = re.sub(r"[-_/\\:]+", " ", s)
    # Remove punctuation except dots between digits (keep version numbers like 3.12 intact)
    s = _NON_ALNUM_KEEP_DOT_RE.sub(" ", s)
    # Strip dots not surrounded by digits
    s = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", s)
    s = _MULTI_SPACE_RE.sub(" ", s).strip()
    return s


def extract_identifiers(name: str) -> set[str]:
    """Extract discriminating alphanumeric, version, env, region, and single-letter ID tokens.

    Used by the strict identifier-mismatch guard to prevent merging distinct entities
    like 'server-a' vs 'server-b', 'v1' vs 'v2', 'eu-west-1' vs 'us-east-1', 'prod' vs 'staging'.
    """
    norm = normalize_lexical(name)
    tokens = norm.split()
    ids: set[str] = set()

    for tok in tokens:
        if tok in _ENV_CANONICAL_MAP:
            ids.add(_ENV_CANONICAL_MAP[tok])
        elif _VERSION_OR_DIGIT_RE.match(tok):
            # Normalize leading zeros on pure numbers? Keep exact token so v1 != v2, 3.10 != 3.12
            ids.add(f"num:{tok}")
        elif _SINGLE_LETTER_RE.match(tok):
            # Single-letter discriminators (e.g. 'server a' vs 'server b', 'sre a' vs 'sre b')
            ids.add(f"let:{tok}")

    return ids


def has_identifier_mismatch(name_a: str, name_b: str) -> bool:
    """Return True if two entity names carry conflicting identifier tokens and MUST NOT merge."""
    ids_a = extract_identifiers(name_a)
    ids_b = extract_identifiers(name_b)
    if not ids_a and not ids_b:
        return False
    # If either side has discriminating identifier tokens and the sets differ, block merge.
    return ids_a != ids_b


class EntityCanonicalizer:
    """4-stage entity canonicalizer:
    1. Lexical normalization
    2. O(1) SQLite entity_aliases lookup
    3. BGE-small cosine >= 0.86 + strict identifier-mismatch guard
    4. rapidfuzz token_sort_ratio >= 88 in cosine gray zone [0.75, 0.86)
    """

    def __init__(
        self,
        db: Database,
        embedder: EmbeddingModel,
        cosine_auto_merge: Optional[float] = None,
        cosine_gray_min: Optional[float] = None,
        rapidfuzz_min: Optional[float] = None,
    ) -> None:
        self.db = db
        self.embedder = embedder
        self.cosine_auto_merge = (
            cosine_auto_merge
            if cosine_auto_merge is not None
            else revision_config.canonicalizer_cosine_auto_merge
        )
        self.cosine_gray_min = (
            cosine_gray_min
            if cosine_gray_min is not None
            else revision_config.canonicalizer_cosine_gray_min
        )
        self.rapidfuzz_min = (
            rapidfuzz_min
            if rapidfuzz_min is not None
            else revision_config.canonicalizer_rapidfuzz_min
        )

    def resolve_entity(
        self,
        raw_name: str,
        entity_type: str = "OTHER",
    ) -> tuple[str, str, bool]:
        """Resolve raw_name to a canonical entity.

        Returns:
            (entity_id, canonical_name, is_new)
        """
        cleaned_raw = (raw_name or "").strip()
        if not cleaned_raw:
            raise ValueError("raw_name must be a non-empty string")

        # Stage 1: Lexical normalization
        alias_norm = normalize_lexical(cleaned_raw)
        if not alias_norm:
            alias_norm = cleaned_raw.lower()

        # Stage 2: O(1) SQLite alias table lookup
        existing_id = self.db.lookup_alias(alias_norm)
        if existing_id:
            ent = self.db.get_entity(existing_id)
            if ent is not None:
                return (ent.entity_id, ent.canonical_name, False)

        # Also check exact normalized canonical_name match in case entity existed without alias
        all_entities = self.db.get_all_entity_embeddings()
        for ent_id, canon_name, _ in all_entities:
            if normalize_lexical(canon_name) == alias_norm:
                self.db.insert_alias(alias_norm, cleaned_raw, ent_id)
                return (ent_id, canon_name, False)

        # Stage 3 & 4: Embedding cosine similarity + strict identifier-mismatch guard + rapidfuzz
        query_vec = self.embedder.encode_one(cleaned_raw)

        best_auto: Optional[tuple[float, str, str]] = None
        best_gray: Optional[tuple[float, float, str, str]] = None

        for ent_id, canon_name, ent_vec in all_entities:
            if ent_vec is None or ent_vec.size != query_vec.size:
                continue

            # Hard Guard: never merge distinct alphanumeric/version/env/region identifiers
            if has_identifier_mismatch(cleaned_raw, canon_name):
                continue

            cos_sim = float(np.dot(query_vec, ent_vec))

            if cos_sim >= self.cosine_auto_merge:
                if best_auto is None or cos_sim > best_auto[0]:
                    best_auto = (cos_sim, ent_id, canon_name)
            elif cos_sim >= self.cosine_gray_min:
                fuzzy_score = float(fuzz.token_sort_ratio(alias_norm, normalize_lexical(canon_name)))
                if fuzzy_score >= self.rapidfuzz_min:
                    if best_gray is None or (fuzzy_score, cos_sim) > (best_gray[0], best_gray[1]):
                        best_gray = (fuzzy_score, cos_sim, ent_id, canon_name)

        if best_auto is not None:
            _, ent_id, canon_name = best_auto
            self.db.insert_alias(alias_norm, cleaned_raw, ent_id)
            logger.debug("Canonicalized '%s' -> '%s' via cosine=%.3f", cleaned_raw, canon_name, best_auto[0])
            return (ent_id, canon_name, False)

        if best_gray is not None:
            _, _, ent_id, canon_name = best_gray
            self.db.insert_alias(alias_norm, cleaned_raw, ent_id)
            logger.debug(
                "Canonicalized '%s' -> '%s' via rapidfuzz=%.1f (cos=%.3f)",
                cleaned_raw,
                canon_name,
                best_gray[0],
                best_gray[1],
            )
            return (ent_id, canon_name, False)

        # No match: create new canonical entity + register its normalized alias
        entity_id = f"ent_{uuid.uuid4().hex[:12]}"
        canonical_name = cleaned_raw
        try:
            self.db.insert_entity(
                entity_id=entity_id,
                canonical_name=canonical_name,
                entity_type=str(entity_type),
                embedding=query_vec,
            )
        except sqlite3.IntegrityError:
            # Rare race/case-sensitivity collision on canonical_name
            for ent in self.db.list_entities():
                if ent.canonical_name == canonical_name:
                    self.db.insert_alias(alias_norm, cleaned_raw, ent.entity_id)
                    return (ent.entity_id, ent.canonical_name, False)
            raise

        self.db.insert_alias(alias_norm, cleaned_raw, entity_id)
        return (entity_id, canonical_name, True)
