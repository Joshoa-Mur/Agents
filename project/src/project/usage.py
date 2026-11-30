"""Общий журнал расходов без зависимости от агента и инструментов."""
from dataclasses import dataclass, field


@dataclass
class Ledger:
    calls: list = field(default_factory=list)

    def add(self, tag, model, usage, seconds=0.0):
        cost = usage.get("cost")
        self.calls.append({
            "tag": tag, "model": model,
            "prompt": usage.get("prompt_tokens", 0),
            "completion": usage.get("completion_tokens", 0),
            "cost": cost, "seconds": round(seconds, 2),
        })
        return cost

    @property
    def total(self):
        if any(call["cost"] is None for call in self.calls):
            return None
        return sum(call["cost"] for call in self.calls)

    def table(self):
        """Сводные строки по модели и метке; не требует pandas."""
        groups = {}
        for call in self.calls:
            key = (call["tag"], call["model"])
            row = groups.setdefault(key, {
                "tag": key[0], "model": key[1], "calls": 0,
                "prompt": 0, "completion": 0, "cost": 0.0, "seconds": 0.0,
            })
            row["calls"] += 1
            for name in ("prompt", "completion", "seconds"):
                row[name] += call[name]
            if row["cost"] is None or call["cost"] is None:
                row["cost"] = None
            else:
                row["cost"] += call["cost"]
        return list(groups.values())


ledger = Ledger()

