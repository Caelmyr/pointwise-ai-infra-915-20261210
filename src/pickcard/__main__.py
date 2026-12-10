import argparse
import json
import sys
from pathlib import Path

from .ledger import Ledger
from .listener import listen
from .probes import bench, demo, fuzz
from .station import entries, transact
from .values import integer


def parser():
    options = argparse.ArgumentParser(prog="pickcard")
    options.add_argument("--ledger", type=Path, default=Path("pickcard.log"))
    modes = options.add_subparsers(dest="mode", required=True)
    command = modes.add_parser("work")
    command.add_argument("operation")
    command.add_argument("input", help="JSON path or - for stdin")
    modes.add_parser("demo")
    modes.add_parser("routes")
    samples = modes.add_parser("bench")
    samples.add_argument("--size", type=int, default=120)
    samples.add_argument("--trials", type=int, default=5)
    replay = modes.add_parser("fuzz")
    replay.add_argument("--rounds", type=int, default=120)
    replay.add_argument("--seed", type=int, default=44)
    http = modes.add_parser("serve")
    http.add_argument("--host", default="127.0.0.1")
    http.add_argument("--port", type=int, default=8080)
    return options


def run(args):
    if args.mode == "routes":
        return entries()
    if args.mode == "bench":
        return bench(integer(args.size, "size", 1, 128), integer(args.trials, "trials", 1, 100))
    if args.mode == "fuzz":
        return fuzz(integer(args.rounds, "rounds", 1, 10000), args.seed)
    ledger = Ledger(args.ledger)
    if args.mode == "serve":
        with listen(ledger, args.host, integer(args.port, "port", 0, 65535)) as server:
            print(json.dumps({"port": server.server_port}), flush=True)
            server.serve_forever()
        return None
    if args.mode == "demo":
        return demo(ledger)
    content = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    return transact(ledger, args.operation, json.loads(content))


def main(argv=None):
    try:
        result = run(parser().parse_args(argv))
    except (OSError, ValueError, RecursionError) as error:
        print(json.dumps({"error": str(error), "status": getattr(error, "status", 400)}), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    if result is not None:
        print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
