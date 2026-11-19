"""Exercise an installed PDFtoMD wheel outside its source tree, with base deps."""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pdftomd
import pymupdf


def main() -> None:
    """Smoke public API, CLI, module, native worker imports and cache identity."""
    from pdftomd import extract_text_from_pdf
    from pdftomd.concurrency import ProcessPoolExecutor

    assert pdftomd.__version__ == "0.3.31"
    assert importlib.metadata.version("pdftomd") == "0.3.31"
    assert importlib.util.find_spec("pdf_text_extractor") is None
    assert importlib.util.find_spec("pytesseract") is None
    assert importlib.util.find_spec("psutil") is None
    assert shutil.which("pdftomd") is not None
    assert "site-packages" in str(Path(pdftomd.__file__).resolve())
    with tempfile.TemporaryDirectory(prefix="pdftomd-smoke-") as temporary:
        work = Path(temporary)
        pdf = work / "report.pdf"
        with pymupdf.open() as document:
            for number in range(1, 9):
                page = document.new_page()
                page.insert_text(
                    (72, 72), f"Portable document page {number}", fontsize=18
                )
                page.insert_text(
                    (72, 110), f"This is native readable text for smoke page {number}."
                )
            document.save(pdf)
        single = extract_text_from_pdf(pdf, workers=1, cache_dir=None)
        with patch(
            "pdftomd.concurrency.ProcessPoolExecutor", wraps=ProcessPoolExecutor
        ) as pool:
            parallel = extract_text_from_pdf(pdf, workers=2, cache_dir=None)
            assert pool.call_count > 0, (
                "Parallel request never constructed a process pool"
            )
        assert single == parallel
        for number in range(1, 9):
            assert f"Portable document page {number}" in single
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env["PDFTOMD_CACHE_DIR"] = str(work / "cache")
        commands = [
            [
                str(
                    Path(sys.executable).with_name(
                        "pdftomd.exe" if os.name == "nt" else "pdftomd"
                    )
                ),
                str(pdf),
                "--workers",
                "2",
            ],
            [sys.executable, "-m", "pdftomd", str(pdf), "--workers", "2"],
        ]
        for command in commands:
            result = subprocess.run(
                command,
                cwd=work,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            assert result.stdout.strip() == single.strip(), result.stderr
            assert "sequential" not in result.stderr.lower(), result.stderr
        cache_files = sorted((work / "cache").glob("pdftomd-*.md"))
        assert cache_files, (
            "Public environment variable/namespace did not produce a cache entry"
        )
        assert not list((work / "cache").glob("pte-*"))
        before = {path.name: path.stat().st_mtime_ns for path in cache_files}
        subprocess.run(commands[1], cwd=work, env=env, check=True, capture_output=True)
        assert before == {path.name: path.stat().st_mtime_ns for path in cache_files}
        for command in (
            [commands[0][0], "--help"],
            [sys.executable, "-m", "pdftomd", "--help"],
        ):
            subprocess.run(command, cwd=work, env=env, check=True, capture_output=True)
        output_file = work / "report.md"
        subprocess.run(
            [commands[0][0], str(pdf), "-o", str(output_file), "--workers", "2"],
            cwd=work,
            env=env,
            check=True,
            capture_output=True,
        )
        assert output_file.read_text(encoding="utf-8").strip() == single.strip()
        print(
            json.dumps(
                {
                    "version": pdftomd.__version__,
                    "python": sys.version,
                    "installed": pdftomd.__file__,
                    "pages": 8,
                    "workers": 2,
                    "markdown_sha256": hashlib.sha256(single.encode()).hexdigest(),
                    "cache_entries": len(cache_files),
                    "checks": "API sequential/parallel; CLI stdout/file; module; help; cache reuse; no aliases; base-only",
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
