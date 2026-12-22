"""Conservative, explicit paper/research risk controls."""
from dataclasses import dataclass
import math
from app.research.costs import Costs

@dataclass
class Risk:
    capital: float = 100000
    risk_fraction: float = .005
    daily_loss_fraction: float = .02
    max_trades: int = 5
    max_consecutive_losses: int = 3
    max_positions: int = 2
    max_utilization: float = .8
    max_sector_fraction: float = .4
    min_rr: float = 1.5
    max_spread_bps: float = 20

    def __post_init__(self):
        if self.capital<=0 or not 0<self.risk_fraction<=1 or not 0<self.daily_loss_fraction<=1 or not 0<self.max_utilization<=1 or not 0<self.max_sector_fraction<=1 or min(self.max_trades,self.max_consecutive_losses,self.max_positions)<1 or self.min_rr<=0 or self.max_spread_bps<=0:
            raise ValueError("Invalid risk limits")

def rejection(r: Risk, *, daily_net=0., trades=0, losses=0, positions=0, spread_bps=None, rr=0., fresh=True):
    if not fresh: return "Stale or insufficient data"
    if daily_net <= -r.capital*r.daily_loss_fraction: return "Daily loss lockout"
    if trades >= r.max_trades: return "Daily trade limit"
    if losses >= r.max_consecutive_losses: return "Consecutive loss lockout"
    if positions >= r.max_positions: return "Position limit"
    if spread_bps is not None and spread_bps > r.max_spread_bps: return "Spread limit"
    if rr < r.min_rr: return "Insufficient net reward/risk"
    return None

def size(r: Risk, entry, stop, direction, available=None, sector_used=0., costs=None):
    costs = costs or Costs()
    if direction not in (-1,1) or min(entry,stop)<=0 or (entry-stop)*direction<=0:
        return 0
    available = r.capital if available is None else max(0.,available)
    cap = min(available,r.capital*r.max_utilization,max(0.,r.capital*r.max_sector_fraction-sector_used))
    hi = max(0,math.floor(cap/entry))
    lo = 0
    en, ex = costs.fill(entry,direction),costs.fill(stop,-direction)
    while lo < hi:
        q = (lo+hi+1)//2
        loss = direction*(en-ex)*q+costs.fees(en,ex,q,direction)
        if loss <= r.capital*r.risk_fraction and en*q <= cap:
            lo=q
        else:
            hi=q-1
    return lo

def trade_economics(entry,stop,target,direction,qty,costs=None):
    costs=costs or Costs()
    if qty<=0: return dict(risk=0.,cost=0.,rr=0.)
    en=costs.fill(entry,direction)
    st=costs.fill(stop,-direction); tg=costs.fill(target,-direction)
    loss=direction*(en-st)*qty+costs.fees(en,st,qty,direction)
    fee=costs.fees(en,tg,qty,direction)
    reward=direction*(tg-en)*qty-fee
    return dict(risk=round(loss,2),cost=round(fee,2),rr=round(reward/loss,3) if loss>0 else 0.)
