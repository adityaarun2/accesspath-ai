"""Relevance classification: 5-fold cross-validation grouped by family, so no notice, revision or
event from one situation appears in both training and test data."""

from __future__ import annotations

import re
from datetime import datetime

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from accesspath.models import NoticeStatus
from accesspath.relevance import closes_link
from accesspath.request_parser import parse_request
from accesspath.routing import route

from .common import LABELS, NOTICES, NOW, PARSED, accuracy_interval, read, report, save

S = read("scenarios")
Y = np.array([LABELS.index(s["label"]) for s in S])
GROUPS = np.array([s["family"] for s in S])


def pair_text(s: dict) -> tuple[str, str]:
    notes = " ".join(f"[{(NOTICES[i]['published'] or 'undated')[:10]}] {NOTICES[i]['text']}" for i in s["notices"])
    return notes, s["request"]


def keyword(s: dict) -> int:
    notes, ask = (t.lower() for t in pair_text(s))
    names = {w for w in re.findall(r"[a-z]{4,}", ask) if w in notes} - {
        "hall",
        "class",
        "building",
        "elevator",
        "entrance",
        "reported",
    }
    if not names:
        return LABELS.index("irrelevant")
    return LABELS.index(
        "directly_relevant" if re.search(r"closed|out of service|not working|unavailable", notes) else "irrelevant"
    )


def features(s: dict) -> list[float]:
    """What the extraction step recovers from text. No gold label or benchmark field is read."""
    ns = [PARSED[i] for i in s["notices"]]
    req = parse_request(s["request"], NOW)
    place = req.places[0]
    last = max(ns, key=lambda n: n.published or datetime.min.replace(tzinfo=NOW.tzinfo))
    out = [n for n in ns if n.status is NoticeStatus.OUTAGE]
    ref = (out or [last])[-1]
    days = lambda d: (req.window.start - d).total_seconds() / 86400 if d else -99.0  # noqa: E731
    return [
        float(place in last.entities), float(not last.entities), float(bool(out)), float(last.status is NoticeStatus.RESTORED),
        float(bool(ref.starts)), days(ref.starts), float(bool(ref.ends)), days(ref.ends), days(ref.published), float(not all(n.published for n in ns)),
        float(req.prefs.step_free), float(ref.category == "elevator"), float(ref.category == "building"), len(ns),
        float(bool(closes_link(ref)) and bool(route(place).uses)),
    ]  # fmt: skip


def cross_validate(make, x) -> np.ndarray:
    pred = np.zeros(len(Y), dtype=int)
    for train, test in GroupKFold(5).split(Y, groups=GROUPS):
        assert not set(GROUPS[train]) & set(GROUPS[test])
        take = (lambda idx: [x[i] for i in idx]) if isinstance(x, list) else (lambda idx: x[idx])
        pred[test] = make().fit(take(train), Y[train]).predict(take(test))
    return pred


def main() -> None:
    from sentence_transformers import SentenceTransformer

    texts = [" || ".join(pair_text(s)) for s in S]
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    a = model.encode([pair_text(s)[0] for s in S], normalize_embeddings=True, batch_size=64)
    b = model.encode([pair_text(s)[1] for s in S], normalize_embeddings=True, batch_size=64)
    x = np.array([features(s) for s in S])
    lr = lambda: LogisticRegression(max_iter=3000, class_weight="balanced")  # noqa: E731
    preds = {
        "Majority class": np.full(len(Y), LABELS.index("irrelevant")),
        "Keyword match": np.array([keyword(s) for s in S]),
        "TF-IDF + logistic regression": cross_validate(lambda: make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=2), lr()), texts),
        "Embedding similarity + logistic regression": cross_validate(lr, (a * b).sum(1, keepdims=True)),
        "Embedding interaction + logistic regression": cross_validate(lr, np.hstack([a * b, np.abs(a - b)])),
        "Extracted features + logistic regression": cross_validate(lambda: make_pipeline(StandardScaler(), lr()), x),
        "Extracted features + gradient boosting": cross_validate(lambda: GradientBoostingClassifier(random_state=0), x),
    }  # fmt: skip
    out = {}
    for name, p in preds.items():
        rows = [{"family": s["family"], "gold": s["label"], "pred": LABELS[i]} for s, i in zip(S, p, strict=True)]
        out[name] = {**report(rows), "accuracy_95ci": accuracy_interval(rows)}
        print(
            f"{name:45} F1 {out[name]['macro_f1']} acc {out[name]['accuracy']} missed {out[name]['missed_disruptions']}"
        )
    save(
        "relevance", {"n": len(S), "families": len(set(GROUPS)), "protocol": "GroupKFold(5) by family", "systems": out}
    )


if __name__ == "__main__":
    main()
