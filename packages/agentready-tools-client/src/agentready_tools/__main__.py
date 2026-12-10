"""Allow the CLI to be launched as python -m agentready_tools."""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
