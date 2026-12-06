#!/usr/bin/env python3
"""Run the main Test-Bereich browser checks against local, pinned snapshots.

Run with Python and Playwright installed and a Chromium executable available:
  python tools/qa-night/run_rendered_checks.py --html /path/index.html \
    --guide /path/hilfe-installation.html --assets /path/assets \
    --browser /path/chromium --html-sha GIT_BLOB --guide-sha GIT_BLOB

The suite uses synthetic accounts and intercepts network traffic. It verifies
browser behavior, not real Supabase authentication, email, RLS or storage.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys


def blob_sha(file):
    contents = file.read_bytes()
    prefix = f"blob {len(contents)}\0".encode()
    return hashlib.sha1(prefix + contents).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("html", "guide", "assets", "browser"):
        parser.add_argument("--"+name, required=True, type=lambda s: Path(s).resolve())
    for name in ("html-sha", "guide-sha"):
        parser.add_argument("--"+name, required=True)
    args = parser.parse_args()
    for path, want in [(args.html, args.html_sha), (args.guide, args.guide_sha)]:
        got = blob_sha(path)
        if want != got:
            parser.error(f"{path.name}: expected blob {want}, got {got}")

    root = Path(__file__).resolve().parent
    core = ["--html", str(args.html), "--browser", str(args.browser)]
    assets = ["--assets", str(args.assets)]
    staged = core + assets + ["--expected-sha", args.html_sha]
    suites = [
        ("rendered_login.py", staged + ["--include-recovery", "--include-recommendations"]),
        ("rendered_progress.py", core),
        ("rendered_retry.py", core),
        ("rendered_course_search.py", staged + ["--include-creation"]),
        ("rendered_flashcard_scope.py", staged),
        ("rendered_trainer_files.py", staged),
        ("rendered_trainer_queue.py", staged),
        ("rendered_mobile_drawer.py", staged),
        ("rendered_accessibility.py", staged),
        ("rendered_install_help.py", ["--index", str(args.html), "--guide", str(args.guide),
                                      "--browser", str(args.browser)] + assets),
    ]
    failed = []
    for script, extra in suites:
        print(f"\n=== {script} ===", flush=True)
        try:
            result = subprocess.run([sys.executable, "-u", str(root/script), *extra],
                                    cwd=root, check=False, timeout=180)
            if result.returncode:
                failed.append(script)
        except subprocess.TimeoutExpired:
            failed.append(f"{script} (timed out)")
    if failed:
        print("\nFailed:", ", ".join(failed), file=sys.stderr)
        return 1
    print(f"\nPASS all {len(suites)} offline browser suites. HTML {args.html_sha}, guide {args.guide_sha}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
