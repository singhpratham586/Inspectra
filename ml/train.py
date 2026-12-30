"""Run both candidates without reading any test images."""

import argparse
from pathlib import Path

from .runner import fit
from .serving import METHODS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["benchmark", "smoke"], default="benchmark")
    parser.add_argument("--root", type=Path, default=Path("runs/benchmark"))
    parser.add_argument("--method", choices=sorted(METHODS))
    args = parser.parse_args()
    for method in [args.method] if args.method else sorted(METHODS):
        name = f"{method}-v1"
        meta = fit(
            method,
            args.root,
            name,
            lambda stage, n, version=name: print(version, n, stage),
            profile=args.profile,
        )
        print(
            name,
            "threshold",
            meta["threshold"],
            "validation F1",
            meta["validation"]["f1"],
            meta["sha256"],
        )


if __name__ == "__main__":
    main()
