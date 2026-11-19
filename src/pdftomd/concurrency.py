"""Multiprocessing and concurrency helpers for parallel PDF page extraction."""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from functools import partial
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

# Conservative per-worker RSS budget (MiB) for the memory-aware auto cap.
# Measured on a 24-page academic PDF: ~220 MiB embedded-only, ~300-400 MiB
# with OCR fallback per single-page run, plus interpreter baseline. 500 MiB
# keeps a full chunk + OCR pixmaps + page analysis under budget.
PER_WORKER_MB = 500
# RAM headroom (MiB) reserved for the OS, parent process, and page cache
# before dividing the remainder among workers.
RESERVED_MB = 1024
# Max pages per worker chunk. A 24-page academic PDF at ~220-400 MiB per
# single-page run fits comfortably, but handing a worker 12+ dense pages
# (OCR pixmaps + page geometry + decoded line dicts) stacks peak RSS
# per process instead of spreading it. Bound chunks so extra parallelism
# comes from more workers (each RAM-budgeted above), not fatter chunks.
MAX_PAGES_PER_CHUNK = 4

# Errors that mean "a process pool is not usable in this environment", as opposed
# to "a worker raised while processing a page". Only the former justifies silently
# re-running the whole page set sequentially.
#   OSError          - fork/spawn failure, missing /dev/shm, EMFILE, PermissionError
#   NotImplementedError / ImportError - platform lacks working multiprocessing
#                      semaphores (e.g. some sandboxes, minimal containers)
#   BrokenProcessPool - pool died before/while accepting work
#   RuntimeError     - "cannot schedule new futures after shutdown", bad/unset
#                      multiprocessing start method
POOL_UNAVAILABLE_ERRORS = (
    OSError,
    NotImplementedError,
    ImportError,
    BrokenProcessPool,
    RuntimeError,
)


def chunk_list[T](items: list[T], num_chunks: int) -> list[list[T]]:
    """Partition a list of items into approximately equal-sized chunks.

    Args:
        items: Sequence of elements to divide.
        num_chunks: Number of chunk buckets to partition items into.

    Returns:
        List of chunk lists partitioned as evenly as possible.
    """
    if not items or num_chunks <= 0:
        return []
    num_chunks = min(num_chunks, len(items))
    k, m = divmod(len(items), num_chunks)
    chunks = []
    for i in range(num_chunks):
        start = i * k + min(i, m)
        end = (i + 1) * k + min(i + 1, m)
        chunks.append(items[start:end])
    return chunks


def _available_memory_mb() -> float | None:
    """Return usable RAM (MiB) or None when it cannot be determined."""
    try:
        import psutil

        return psutil.virtual_memory().available / (1024 * 1024)
    except Exception:
        pass
    try:
        sysconf = getattr(os, "sysconf", None)
        if sysconf is None:
            return None
        pagesize = sysconf("SC_PAGE_SIZE")
        avail_pages = sysconf("SC_AVPHYS_PAGES")
        return (pagesize * avail_pages) / (1024 * 1024)
    except Exception:
        return None


def memory_worker_cap(per_worker_mb: float = PER_WORKER_MB) -> int | None:
    """Return a worker ceiling from available RAM, or None when unknown.

    Budget: (available - RESERVED_MB) // PER_WORKER_MB, floored at 1 when
    any positive headroom remains; None when RAM cannot be read.
    """
    available = _available_memory_mb()
    if available is None:
        return None
    headroom = available - RESERVED_MB
    if headroom <= 0:
        return 1
    return max(1, int(headroom // per_worker_mb))


def resolve_worker_count(requested_workers: int | None, num_items: int) -> int:
    """Determine the optimal number of worker processes to use.

    Args:
        requested_workers: Explicit worker count or None for automatic calculation.
        num_items: Total number of work items (e.g., pages) to process.

    Returns:
        Effective worker count resolved within bounds [1, min(cpu_count, num_items, 8)],
        further capped by available RAM for the auto (None) path. Explicit
        --workers requests are honored as-is: callers who measured their box
        keep control, and tests pinning exact counts stay deterministic.
    """
    if requested_workers is not None:
        return max(1, min(requested_workers, num_items))
    if num_items <= 1:
        return 1
    cpu_count = os.cpu_count() or 1
    # Cap auto-workers at min(cpu_count, num_items, 8) to avoid fork thrashing
    auto = max(1, min(cpu_count, num_items, 8))
    mem_cap = memory_worker_cap()
    if mem_cap is not None:
        auto = min(auto, max(1, mem_cap))
    return auto


def _dispatch_worker(
    worker_fn: Callable[..., list[tuple[int, str]]],
    pdf_path: Path,
    chunk: list[int],
    kwargs: dict[str, Any],
) -> list[tuple[int, str]]:
    """Top-level helper executed inside child worker processes."""
    return worker_fn(pdf_path, chunk, **kwargs)


def parallel_process_pages(
    worker_fn: Callable[..., list[tuple[int, str]]],
    pdf_path: Path,
    page_numbers: list[int],
    *,
    workers: int | None = None,
    **kwargs: Any,
) -> list[tuple[int, str]]:
    """Process PDF pages in parallel across multiple worker processes.

    Cleanly degrades to sequential in-process execution when workers=1 or
    for single-page tasks.

    Args:
        worker_fn: Top-level callable taking (pdf_path, page_chunk, **kwargs)
                   and returning list[tuple[page_number, text]].
        pdf_path: Path to the PDF file.
        page_numbers: List of 1-indexed page numbers.
        workers: Optional explicit worker process count.
        **kwargs: Extra keyword arguments passed to worker_fn.

    Returns:
        Sorted list of (page_number, text) tuples.
    """
    if not page_numbers:
        return []

    actual_workers = resolve_worker_count(workers, len(page_numbers))

    def _bounded_chunks() -> list[list[int]]:
        """Split the page set into MAX_PAGES_PER_CHUNK slices in order."""
        base = (
            chunk_list(page_numbers, actual_workers)
            if actual_workers > 1
            else [list(page_numbers)]
        )
        if not any(len(chunk) > MAX_PAGES_PER_CHUNK for chunk in base):
            return base
        bounded: list[list[int]] = []
        for chunk in base:
            bounded.extend(
                chunk[i : i + MAX_PAGES_PER_CHUNK]
                for i in range(0, len(chunk), MAX_PAGES_PER_CHUNK)
            )
        return bounded

    chunks = _bounded_chunks()
    if actual_workers <= 1 or len(page_numbers) == 1 or len(chunks) <= 1:
        # Sequential: stream bounded slices so a 1-worker run never holds
        # a whole document (page_records, raw_blocks, line dicts) at once.
        results: list[tuple[int, str]] = []
        for chunk in chunks:
            results.extend(worker_fn(pdf_path, chunk, **kwargs))
        results.sort(key=lambda item: item[0])
        return results

    # Only pool creation/submission is guarded. Exceptions raised inside a worker
    # surface from future.result() and must propagate to the caller with their
    # original traceback -- retrying them sequentially would duplicate side
    # effects (e.g. image writes) and hide real per-page bugs.
    try:
        executor = ProcessPoolExecutor(max_workers=actual_workers)
    except POOL_UNAVAILABLE_ERRORS:
        results = []
        for chunk in chunks:
            results.extend(worker_fn(pdf_path, chunk, **kwargs))
        results.sort(key=lambda item: item[0])
        return results

    results = []
    with executor:
        task_fn = partial(_dispatch_worker, worker_fn, pdf_path, kwargs=kwargs)
        try:
            futures = [executor.submit(task_fn, chunk) for chunk in chunks]
        except POOL_UNAVAILABLE_ERRORS:
            # Nothing has run to completion yet; drop any accepted work and
            # fall back to sequential execution over the same bounded chunks.
            executor.shutdown(wait=True, cancel_futures=True)
            results = []
            for chunk in chunks:
                results.extend(worker_fn(pdf_path, chunk, **kwargs))
            results.sort(key=lambda item: item[0])
            return results
        for future in as_completed(futures):
            results.extend(future.result())

    results.sort(key=lambda item: item[0])
    return results


__all__ = [
    "chunk_list",
    "resolve_worker_count",
    "memory_worker_cap",
    "parallel_process_pages",
    "MAX_PAGES_PER_CHUNK",
    "PER_WORKER_MB",
    "RESERVED_MB",
]
