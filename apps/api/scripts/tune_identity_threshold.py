"""Tune IDENTITY_THRESHOLD on an evaluation set (TNC-20).

Usage: python scripts/tune_identity_threshold.py EVAL_DIR [--checker basic|insightface]

EVAL_DIR holds consented, licensed photos only (never commit it). Layout:
  same/<name>_a.jpg, same/<name>_b.jpg   two photos of the same person (or a faithful render)
  diff/<name>_a.jpg, diff/<name>_b.jpg   photos of different people (or a render that changed the face)
Prints the score distributions and the threshold with the best accuracy. Aim for >= 50 pairs.
"""

import argparse
from pathlib import Path

from app.services import face_identity as fi


def _pairs(folder: Path) -> list[tuple[Path, Path]]:
    return [(a, a.with_name(a.name.replace("_a.", "_b."))) for a in sorted(folder.glob("*_a.*"))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("eval_dir", type=Path)
    ap.add_argument("--checker", default="basic", choices=["basic", "insightface"])
    args = ap.parse_args()
    scores: list[tuple[float, bool]] = []
    for label, folder in ((True, args.eval_dir / "same"), (False, args.eval_dir / "diff")):
        for a, b in _pairs(folder):
            scores.append((fi.similarity_from_bytes(args.checker, a.read_bytes(), b.read_bytes()), label))
    if not scores:
        raise SystemExit("no pairs found")
    best = max((t / 100 for t in range(50, 100)), key=lambda t: sum((s >= t) == lab for s, lab in scores))
    acc = sum((s >= best) == lab for s, lab in scores) / len(scores)
    print(f"{len(scores)} pairs; best threshold {best:.2f} (accuracy {acc:.1%})")


if __name__ == "__main__":
    main()
