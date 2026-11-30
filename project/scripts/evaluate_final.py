"""Validate offline by default. --run explicitly enables paid model calls."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from project.final_eval import CONFIGS, TASKS, configurations, load_tasks, run_benchmark


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', help='Run real paid model requests')
    parser.add_argument('--tasks', type=Path, default=TASKS)
    parser.add_argument('--limit', type=int, help='First N tasks (same selection for every config)')
    parser.add_argument('--configs', nargs='+', choices=CONFIGS, default=list(CONFIGS))
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parents[1] / 'reports/final/latest')
    parser.add_argument('--resume', action='store_true', help='Skip checkpointed pairs, including failures')
    parser.add_argument('--task-limit-usd', type=float, default=0.15)
    parser.add_argument('--day-limit-usd', type=float, default=3.0)
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error('--limit must be positive')
    if args.task_limit_usd <= 0 or args.day_limit_usd <= 0:
        parser.error('Budget limits must be positive')
    tasks = load_tasks(args.tasks)
    tasks = tasks[:args.limit] if args.limit else tasks
    names = list(dict.fromkeys(args.configs))
    if not args.run:
        print(json.dumps({'mode': 'validation_only', 'tasks': len(tasks), 'configs': {n: configurations()[n] for n in names},
                          'paid_calls': 0, 'note': 'No model/catalog/embedding requests. --run is required.'}, indent=2))
        return 0
    try:
        rows = run_benchmark(tasks, names, args.output, resume=args.resume,
                             task_limit=args.task_limit_usd, day_limit=args.day_limit_usd)
    except (ValueError, OSError, ImportError) as error:
        print(f'Benchmark could not start: {type(error).__name__}', file=sys.stderr)
        return 2
    print(f'Completed {len(rows)} pairs; report: {args.output.resolve() / "report.md"}')
    return int(any(row.get('error_type') for row in rows))


if __name__ == '__main__':
    raise SystemExit(main())
