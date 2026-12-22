"""Configurable NSE intraday equity cost estimates, in rupees."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Costs:
    brokerage_rate: float = .001
    brokerage_cap: float = 20
    brokerage_min: float = 5
    small_order_cap_rate: float = .025
    stt: float = .00025
    stamp: float = .00003
    exchange: float = .0000307
    sebi: float = .000001
    ipft: float = .000001
    gst: float = .18
    slippage_bps: float = 5
    spread_bps: float = 2

    def __post_init__(self):
        import math
        if any(not math.isfinite(v) or v < 0 for v in vars(self).values()):
            raise ValueError("Costs cannot be negative")

    def fill(self, price: float, side: int) -> float:
        return price*(1+side*(self.slippage_bps+self.spread_bps/2)/10000)

    def fees(self, entry: float, exit: float, qty: int, direction: int) -> float:
        buy, sell = (entry*qty,exit*qty) if direction == 1 else (exit*qty,entry*qty)
        brokerage = sum(min(self.brokerage_cap,max(x*self.brokerage_rate,min(self.brokerage_min,x*self.small_order_cap_rate))) for x in (buy,sell))
        exchange = (buy+sell)*(self.exchange+self.sebi+self.ipft)
        return brokerage+exchange+self.gst*(brokerage+exchange)+sell*self.stt+buy*self.stamp
