"""CLI for importing and training city packs."""
import argparse
import json

from city_training.pack import import_pack


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import-pack")
    imp.add_argument("--source", required=True)
    imp.add_argument("--apply", action="store_true", help="Write the validated pack. Default is dry run.")
    train = sub.add_parser("train")
    train.add_argument("--city", required=True)
    train.add_argument("--version", required=True)
    train.add_argument("--activate", action="store_true", help="Select this version for API use.")
    args = parser.parse_args()
    if args.command == "import-pack":
        pack, errors = import_pack(args.source, apply=args.apply)
        if errors:
            print(json.dumps({"errors": errors}, indent=2))
            return 1
        print(json.dumps({"mode": "imported" if args.apply else "dry-run",
            "city_id": pack["manifest"]["city_id"], "localities": len(pack["localities"]),
            "parcels": len(pack["parcels"]), "duplicates_removed": pack["duplicates_removed"]}, indent=2))
    else:
        from city_training.train import train_city
        try:
            report = train_city(args.city, args.version, activate=args.activate)
        except (ValueError, FileNotFoundError) as exc:
            print(str(exc))
            return 1
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
