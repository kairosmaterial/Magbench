"""Run from the repository root with python -m pes."""
import argparse
import json
from pathlib import Path


def main():
    sets = ("core", "independent", "third")
    parser = argparse.ArgumentParser(description="MagBench-PES")
    subcommands = parser.add_subparsers(dest="command", required=True)
    predict = subcommands.add_parser("predict", help="Evaluate fixed magnetic states")
    score = subcommands.add_parser("score", help="Score complete prediction files")
    for command in (predict, score):
        command.add_argument("--data", type=Path, required=True)
        command.add_argument("--set", choices=(*sets, "all"), default="all")
    predict.add_argument("--output", type=Path, required=True)
    predict.add_argument("--checkpoint", type=Path, required=True)
    predict.add_argument("--adapter", default="prophet-spin", help="prophet-spin or module:factory")
    predict.add_argument("--device", default="cuda")
    predict.add_argument("--axis", choices=("x", "y", "z"), default="z")
    predict.add_argument("--batch-size", type=int, default=8)
    predict.add_argument("--efs", action="store_true", help="Include forces and optional stress")
    predict.add_argument("--resume", action="store_true")
    score.add_argument("--predictions", type=Path, required=True)
    score.add_argument("--coverage", type=Path, help="Restrict to structures covered by these predictions")
    args = parser.parse_args()
    names = sets if args.set == "all" else (args.set,)
    if args.command == "predict":
        from .predict import run
        run(args, names)
    else:
        from .score import evaluate
        result = {name: evaluate(args.data, name, args.predictions, args.coverage) for name in names}
        print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
