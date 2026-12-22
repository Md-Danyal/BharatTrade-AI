"""Compatibility replay adapter. Live candles are stored separately."""
import json
from pathlib import Path
from app.research.schema import upgrade
from app.research.live import LiveEngine

class TickCandleEngine(LiveEngine):
    def finalize_ready(self,watermark):
        self.finalize(watermark-35)

def replay_file(path):
    upgrade()
    engine=TickCandleEngine()
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            try: engine.process(json.loads(line))
            except json.JSONDecodeError: engine.stats["invalid_lines"]+=1
    print(dict(engine.stats))
    print("Pending incomplete candles:",len(engine.pending))
