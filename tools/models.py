"""Print or read the recommendations in the kit's model snapshot."""
import argparse
import json
import os
from datetime import date
from pathlib import Path

SNAPSHOT = Path(__file__).resolve().parents[1] / "models.json"
OVERRIDES = {"drafter": "WORDSMITH_WRITER_MODEL", "judge": "WORDSMITH_JUDGE_MODEL",
             "second_reviewer": "WORDSMITH_REVIEWER_MODEL"}


def recommendations():
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def model_for(role):
    return os.environ.get(OVERRIDES[role]) or next(
        row["recommended"] for row in recommendations() if row["role"] == role
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="warn about recommendations older than 90 days")
    args = parser.parse_args()
    rows = recommendations()
    print("Role             Recommended        Provider        Reviewed")
    for row in rows:
        print("{role:16} {recommended:18} {provider:15} {reviewed}".format(**row))
    for row in rows:
        if args.check and (date.today() - date.fromisoformat(row["reviewed"])).days > 90:
            print(f"Warning: {row['role']} is a snapshot from {row['reviewed']}. "
                  "A more capable or cheaper model may now be better.")


if __name__ == "__main__":
    main()
