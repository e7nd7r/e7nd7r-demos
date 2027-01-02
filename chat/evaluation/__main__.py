import asyncio
import sys
from datetime import datetime
from pathlib import Path

from chat.main import agent
from evaluation.command import command

folder = Path(__file__).parent / "results" / f"{datetime.now():%Y-%m-%d-%H%M%S}"
asyncio.run(command(sys.argv[1:], agent, folder))
