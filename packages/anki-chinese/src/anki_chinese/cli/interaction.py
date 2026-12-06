from __future__ import annotations

from rich.console import Console


def preview_unless_confirmed(
    console: Console,
    *,
    dry_run: bool,
    confirm: bool,
    action: str,
) -> bool:
    """Return True for preview mode unless `--confirm` was explicitly passed."""
    if dry_run:
        return True
    if confirm:
        return False
    console.print(f"[dim]{action} preview only. Pass --confirm to apply.[/dim]")
    return True
