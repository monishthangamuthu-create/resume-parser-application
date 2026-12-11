"""Compare aligned gold and predicted JSON arrays using field-level metrics."""
import argparse
import json
from pathlib import Path

from resume_parser.evaluation import evaluate


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("gold", type=Path, help="JSON file containing the labeled records")
    cli.add_argument("predicted", type=Path, help="JSON file containing extracted records in the same order")
    args = cli.parse_args()
    gold = json.loads(args.gold.read_text(encoding="utf-8"))
    predicted = json.loads(args.predicted.read_text(encoding="utf-8"))
    print(json.dumps(evaluate(gold, predicted), indent=2))


if __name__ == "__main__":
    main()
