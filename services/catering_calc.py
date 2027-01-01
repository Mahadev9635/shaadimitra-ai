from dataclasses import dataclass
from typing import Dict

@dataclass
class Estimate:
    effective_guests: int
    rice_kg: float
    flour_kg: float
    veg_kg: float
    protein_kg: float
    oil_l: float
    cost_inr: float

def calc_catering(guests: int, menu: str = "veg", margin_pct: float = 10.0, plate_cost: float = 850.0) -> Estimate:
    g = max(0, int(guests))
    eff = int(round(g * (1.0 + max(0.0, margin_pct) / 100.0)))
    protein_g = 110.0 if menu == "veg" else 160.0
    oil_ml = 45.0 if menu == "veg" else 55.0
    return Estimate(
        effective_guests=eff,
        rice_kg=round(eff * 0.11, 2),
        flour_kg=round(eff * 0.12, 2),
        veg_kg=round(eff * 0.22, 2),
        protein_kg=round(eff * (protein_g / 1000.0), 2),
        oil_l=round(eff * (oil_ml / 1000.0), 2),
        cost_inr=round(eff * plate_cost, 2),
    )

def budget_split(total: float) -> Dict[str, float]:
    weights = {
        "Venue & Decor": 0.30, "Catering & Food": 0.28, "Clothing & Jewellery": 0.18,
        "Photography & Video": 0.10, "Makeup, DJ & Entertainment": 0.07, "Transport & Buffer": 0.07,
    }
    return {k: round(total * v, 2) for k, v in weights.items()}
