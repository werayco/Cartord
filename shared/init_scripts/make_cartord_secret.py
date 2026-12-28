import argparse
import json
import os
from pathlib import Path
from dotenv import dotenv_values

DEFAULT_ENV = Path(__file__).resolve().parents[1] / "compose_files" / ".env.k8s"

def parse_env_file(path: Path) -> dict:
    return dict(dotenv_values(path, encoding="utf-8-sig", interpolate=False))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("env_file", nargs="?", type=Path, default=DEFAULT_ENV)
    parser.add_argument("-o", "--output", type=Path, default=Path("cartord-secret.json"))
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing output file")
    args = parser.parse_args()
    source = args.env_file.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if not source.is_file():
        parser.error(f"Input file does not exist: {source}")
    if source == output:
        parser.error("Input and output must be different files")
    values = parse_env_file(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if args.overwrite else os.O_EXCL)
    try:
        fd = os.open(output, flags, 0o600)
    except FileExistsError:
        parser.error(f"Output already exists: {output}. Use --overwrite to replace it.")
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(values, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(f"Wrote {len(values)} keys to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
