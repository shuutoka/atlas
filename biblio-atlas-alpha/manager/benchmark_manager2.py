"""Synthetic data only. Never modifies a user database. Run from any directory."""

import contextlib
import json
import os
from pathlib import Path
import statistics
import tempfile
import time


def run():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["BIBLIO_ATLAS_HOME"] = tmp
        import atlas as A
        import workspace as W

        results = []
        with contextlib.closing(A.connect()) as db:
            for size in [699, 1000, 10000, 50000]:
                current = db.execute("SELECT count(*) FROM element").fetchone()[0]
                start = time.perf_counter()
                with db:
                    for n in range(current, size):
                        d = A.empty()
                        d.update(
                            name=f"Volcan synthétique {n:06d}",
                            country="Pays synthétique",
                            lat=(n % 17000) / 100 - 85,
                            lon=(n % 35000) / 100 - 175,
                            description="Description synthétique de benchmark. " * 25,
                            tags=["synthétique"],
                            published=True,
                        )
                        A.insert(db, d)
                generation = time.perf_counter() - start
                measurements = {"size": size, "generation_s": round(generation, 3)}
                for name, fn in [
                    ("page_ms", lambda: W.query(db, {})),
                    (
                        "last_page_ms",
                        lambda: W.query(db, {"offset": max(0, size - 100)}),
                    ),
                    ("search_ms", lambda: W.query(db, {"q": "synthétique 001"})),
                    ("detail_ms", lambda: W.detail(db, "VOL-000001")),
                    ("info_ms", lambda: W.info(db)),
                    (
                        "diagnostics_ms",
                        lambda: W.dispatch(db, {"cmd": "diagnostics"}, None),
                    ),
                ]:
                    times = []
                    for _ in range(5):
                        start = time.perf_counter()
                        result = fn()
                        times.append((time.perf_counter() - start) * 1000)
                    measurements[name] = round(statistics.median(times), 2)
                    if name == "page_ms":
                        measurements["page_bytes"] = len(A.dump(result).encode())
                measurements["database_mb"] = round(
                    (A.ROOT / "atlas.sqlite").stat().st_size / 1024**2, 2
                )
                results.append(measurements)
                print(json.dumps(measurements), flush=True)
    return results


if __name__ == "__main__":
    run()
