"""One-shot CLI. Exit: 0 complete, 1 failed, 2 partial, 3 fatal/overlap."""
import argparse
import logging
import sys

from extractor.config import Settings
from extractor.services.extraction_coordinator import ExtractionCoordinator, SOURCES
from extractor.storage.bronze_storage import ConcurrentExecutionError


def main(argv=None):
    parser = argparse.ArgumentParser(description="Download original NVDA data into filesystem Bronze")
    parser.add_argument("--source", choices=["all", *SOURCES], default="all")
    parser.add_argument("--scheduled", action="store_true", help="Run the automatic source scheduler")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    # HTTP library logs may contain signed redirect URLs; never enable them.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        if args.scheduled:
            from extractor.scheduler import run_scheduler
            return run_scheduler()
        manifest = ExtractionCoordinator(Settings.from_env()).run(None if args.source == "all" else [args.source])
        return {"COMPLETED": 0, "FAILED": 1, "PARTIAL": 2}[manifest["status"]]
    except ConcurrentExecutionError:
        logging.error("Extractor overlap rejected: another process holds the Bronze lock")
        return 3
    except KeyboardInterrupt:
        logging.error("Extraction interrupted; no unfinished batch is advertised as complete")
        return 3
    except Exception:
        logging.error("Fatal extractor configuration or storage error; no final batch published")
        return 3


if __name__ == "__main__":
    sys.exit(main())
