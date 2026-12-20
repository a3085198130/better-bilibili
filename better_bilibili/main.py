if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from better_bilibili.app import run

if __name__ == "__main__":
    raise SystemExit(run())
