"""Read-only Parquet validation; original bytes are never reserialized."""
from pathlib import Path
import duckdb
from .base import ValidationError, ValidationResult


class HuggingFaceSource:
    name = "huggingface"
    url = "https://huggingface.co/datasets/AmirTrader/YahooFinance/resolve/main/data/daily/NVDA.parquet"
    extension = "parquet"
    required_fields = {"date", "open", "high", "low", "close", "adj_close", "volume"}

    def validate(self, path: Path) -> ValidationResult:
        try:
            with duckdb.connect(":memory:") as con:
                con.execute("SET threads=1")
                schema = con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [str(path)]).fetchall()
                if not self.required_fields.issubset({row[0] for row in schema}):
                    raise ValidationError("Parquet required columns are missing")
                # Force decoding of every column, not merely footer statistics.
                relation = con.execute("SELECT * FROM read_parquet(?)", [str(path)])
                while relation.fetchmany(4096):
                    pass
                count, lo, hi, invalid = con.execute(
                    "SELECT count(*), min(try_cast(date AS DATE)), max(try_cast(date AS DATE)), "
                    "count(*) FILTER (WHERE try_cast(date AS DATE) IS NULL) FROM read_parquet(?)", [str(path)]
                ).fetchone()
                if count == 0 or invalid:
                    raise ValidationError("Parquet has no rows or invalid dates")
                return ValidationResult(count, lo.isoformat(), hi.isoformat(),
                                        {"schema": {r[0]: r[1] for r in schema}})
        except ValidationError:
            raise
        except Exception:
            raise ValidationError("Invalid or unreadable Parquet content") from None
