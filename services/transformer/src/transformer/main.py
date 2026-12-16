"""One-shot Silver command line. No credentials or raw exception text is logged."""
import argparse
import json
from pymongo.errors import PyMongoError
from transformer.config import Config, connect
from transformer.errors import ProcessingError, LockBusy
from transformer.services.transformation_coordinator import run


def main(argv=None):
    parser = argparse.ArgumentParser(description='Transform finalized local Bronze snapshots into MongoDB Silver')
    parser.add_argument('--scheduled', action='store_true', help='Run automatic Silver/Gold scheduling')
    parser.add_argument('--stage', choices=['silver', 'gold', 'all'], default='silver')
    parser.add_argument('--source', choices=['all', 'huggingface', 'sec', 'nvidia'], default='all')
    parser.add_argument('--dry-run', action='store_true', help='Validate and analyze without database writes')
    parser.add_argument('--transformation-version', default='1.0.0', help='Explicit semantic transformation contract version; changes require all sources')
    parser.add_argument('--calculation-version', default='1.0.0')
    args = parser.parse_args(argv)
    if args.scheduled:
        if args.dry_run or args.source != 'all' or args.stage != 'silver':
            parser.error('--scheduled cannot be combined with manual stage/source/dry-run options')
        from transformer.scheduler import serve
        return serve()
    if args.stage in ('gold', 'all') and args.source != 'all':
        parser.error('Gold and combined stages require --source all')
    db = None
    try:
        config = Config.from_env()
        db = connect(config)
        if args.stage == 'silver':
            result = run(config, db, sources=None if args.source == 'all' else [args.source], version=args.transformation_version, dry_run=args.dry_run)
        elif args.stage == 'gold':
            from transformer.gold.coordinator import run_gold
            result = run_gold(config, db, dry_run=args.dry_run, calculation_version=args.calculation_version)
        else:
            from transformer.gold.coordinator import _run_gold
            from transformer.services.transformation_coordinator import writer_lock, _run, SOURCES
            with writer_lock(config.state_root):
                silver = _run(config, db, list(SOURCES), args.transformation_version, args.dry_run, None)
                if silver['status'] != 'COMPLETED':
                    result = silver
                else:
                    gold = _run_gold(config, db, dry_run=args.dry_run, calculation_version=args.calculation_version)
                    result = {'status': gold['status'], 'silver': silver, 'gold': gold,
                              'preview_policy': 'Gold uses currently persisted ready Silver; proposed dry-run Silver changes are not materialized' if args.dry_run else None}
        print(json.dumps(result, sort_keys=True, default=str))
        return {'COMPLETED':0, 'PARTIAL':2, 'FAILED':1}[result['status']]
    except LockBusy as error:
        print(json.dumps({'status':'FAILED','error_code':error.code}))
        return 3
    except ProcessingError as error:
        print(json.dumps({'status':'FAILED','error_code':error.code}))
        return 3 if error.code.startswith(('RECOVERY_', 'VERSION_REPROCESS', 'CONCURRENT_')) else 1
    except (PyMongoError, ValueError, OSError):
        print(json.dumps({'status':'FAILED','error_code':'DATABASE_OR_CONFIGURATION_ERROR'}))
        return 1
    except Exception:
        print(json.dumps({'status':'FAILED','error_code':'UNEXPECTED_PROCESSING_ERROR'}))
        return 1
    finally:
        if db is not None:
            db.client.close()


if __name__ == '__main__':
    raise SystemExit(main())
