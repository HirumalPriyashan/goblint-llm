"""Benchmark tasks: the TSV manifests (tasks_*.tsv, written by scripts/select_tasks.py), and reading their sources."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from racellm.config import BENCH_DIR


@dataclass(frozen=True)
class Task:
    yml: str        # e.g. pthread/fib_bench-1.yml, relative to <bench>/c; the task's identity
    input: str      # the C file (.c or preprocessed .i), relative to <bench>/c
    expected: str   # SV-COMP expected verdict: "true" (race-free) or "false" (racy)
    arch: str
    loc: int
    subdir: str

    @property
    def slug(self) -> str:
        return self.yml.replace("/", "__").rsplit(".", 1)[0]

    def source_path(self, bench: Path = BENCH_DIR) -> Path:
        return Path(bench) / "c" / self.input


def load_manifest(path) -> list:
    lines = Path(path).read_text(encoding="utf-8").strip().split("\n")
    header = lines[0].split("\t")
    tasks = []
    for line in lines[1:]:
        row = dict(zip(header, line.split("\t")))
        tasks.append(Task(yml=row["yml"], input=row["input"], expected=row["expected"],
                          arch=row.get("arch", ""), loc=int(row.get("loc") or 0), subdir=row.get("subdir", "")))
    return tasks


def adhoc_task(path) -> Task:
    """A Task for a C file outside the benchmark (for `racellm ask`); expected verdict unknown."""
    p = Path(path).resolve()
    loc = sum(1 for line in p.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip())
    return Task(yml=p.name, input=str(p), expected="unknown", arch="", loc=loc, subdir="adhoc")


def source_file(task: Task, bench: Path = BENCH_DIR) -> Path:
    return Path(task.input) if Path(task.input).is_absolute() else task.source_path(bench)


def read_source(task: Task, bench: Path = BENCH_DIR) -> str:
    return source_file(task, bench).read_text(encoding="utf-8", errors="replace")
