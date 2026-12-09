"""Start-up guard for fit scripts: stop unless rapid_mmm is imported from
the checkout this script lives in.

Standalone on purpose (standard library plus `import rapid_mmm`): it must
give a clear message even when the imported package is another checkout's
older code, which may not have rapid_mmm.checkout. Same rule as
rapid_mmm.checkout.require_checkout, which every fit command runs too.

    import checkout_guard
    checkout_guard.require(__file__)
"""

from __future__ import annotations

import os
from pathlib import Path


def _norm(p) -> str:
    return os.path.normcase(os.path.realpath(str(p)))


def require(script: str, package_file: str | None = None) -> Path:
    root = Path(os.path.realpath(script)).parent.parent
    if package_file is None:
        try:
            import rapid_mmm
        except ImportError:
            raise SystemExit(f"Stopped: rapid_mmm can't be imported. Run with "
                             f"PYTHONPATH={root / 'src'}.") from None
        package_file = rapid_mmm.__file__
    pkg, base = _norm(package_file), _norm(root)
    try:
        inside = os.path.commonpath([pkg, base]) == base
    except ValueError:          # different drives on Windows
        inside = False
    if not inside:
        raise SystemExit(
            f"Stopped: rapid_mmm was imported from {Path(package_file).parent}, but "
            f"{Path(script).name} lives in {root}. The run would use another checkout's "
            f"code. Run it with PYTHONPATH={root / 'src'} (or reinstall: pip install -e "
            f"{root}), then try again.")
    return root
