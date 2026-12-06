"""Positions actuelles valorisées au dernier cours : lignes, valeur, plus-value latente et effet de change."""
from dataclasses import dataclass, field
from typing import Any

from app.domain.holdings import EPSILON, Position, Replay, third_party_quantity
from app.models.portfolio_holding import PortfolioHolding
from app.services.investissement.portfolio.books import FxBook


@dataclass
class PositionsValuation:
    lines: list[dict[str, Any]] = field(default_factory=list)
    value_eur: float = 0.0
    unrealized_eur: float = 0.0
    unrealized_cost_eur: float = 0.0
    fx_effect_eur: float = 0.0
    discount_eur: float = 0.0  # part de la plus-value latente due à la décote d'achat
    third_party_value_eur: float = 0.0  # parts détenues pour un tiers (incluses dans `value_eur`)
    third_party_cost_eur: float = 0.0
    third_party_unrealized_eur: float = 0.0  # part de `unrealized_eur` qui revient aux tiers
    unpriced: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)


def _line(ticker: str, pos: Position, meta: PortfolioHolding | None, quote: dict[str, Any], pru: float | None,
          cost_eur: float | None, priced: bool, price: float, value_eur: float, unrealized: float | None,
          unrealized_pct: float | None, local: float | None, fx_effect: float | None,
          discount: float | None = None) -> dict[str, Any]:
    return {
        "ticker": ticker,
        "asset_name": (meta.asset_name if meta else None) or pos.asset_name or ticker,
        "quantity": round(pos.quantity, 6),
        "currency": pos.currency,
        "avg_cost": round(pru, 4) if pru else None,
        "cost_eur": cost_eur,
        "price": round(price, 4) if priced else None,
        "price_currency": quote.get("currency") if priced else None,
        "price_date": quote.get("price_date") if priced else None,
        "price_stale": bool(quote.get("stale", True)) if priced else True,
        "priced": priced,
        "value_eur": round(value_eur, 2),
        "unrealized_eur": round(unrealized, 2) if unrealized is not None else None,
        "unrealized_pct": round(unrealized_pct, 2) if unrealized_pct is not None else None,
        "unrealized_local": round(local, 2) if local is not None else None,
        "fx_effect_eur": round(fx_effect, 2) if fx_effect is not None else None,
        # Plus-value latente = décote d'achat + gain de marché (seulement si un cours de référence a été saisi)
        "discount_eur": round(discount, 2) if discount is not None else None,
        "market_gain_eur": round(unrealized - discount, 2) if discount is not None and unrealized is not None else None,
        "held_for": meta.held_for if meta else None,
        "held_for_quantity": meta.held_for_quantity if meta else None,
        "held_for_value_eur": 0.0,
        "held_for_cost_eur": 0.0,
    }


def _third_party_share(line: dict[str, Any], pos: Position, out: PositionsValuation) -> None:
    """Valeur et coût des parts de la ligne détenues pour un tiers, au prorata des quantités."""
    held = third_party_quantity(pos.quantity, line["held_for"], line["held_for_quantity"])
    if held <= EPSILON or pos.quantity <= EPSILON:
        return
    ratio = held / pos.quantity
    line["held_for_value_eur"] = round(line["value_eur"] * ratio, 2)
    line["held_for_cost_eur"] = round((line["cost_eur"] or 0.0) * ratio, 2)
    out.third_party_value_eur += line["value_eur"] * ratio
    out.third_party_cost_eur += (line["cost_eur"] or 0.0) * ratio
    if line["unrealized_eur"] is not None:
        out.third_party_unrealized_eur += line["unrealized_eur"] * ratio


async def value_positions(replay: Replay, tickers: list[str], quotes: dict[str, Any], fx: FxBook,
                          holdings_meta: dict[str, PortfolioHolding]) -> PositionsValuation:
    """Valorise chaque position détenue ; les totaux se cumulent ligne à ligne, dans l'ordre des tickers."""
    out = PositionsValuation()
    for ticker in tickers:
        pos = replay.positions[ticker]
        quote = quotes.get(ticker, {})
        price = quote.get("price") or 0.0
        price_eur = quote.get("price_eur") or 0.0
        priced = price > 0 and price_eur > 0
        cost_eur = round(pos.cost_eur, 2) if pos.cost_eur else None
        pru = pos.cost / pos.quantity if pos.cost else None
        if priced:
            value_eur = pos.quantity * price_eur
            if quote.get("stale"):
                out.stale.append(ticker)
        elif cost_eur is not None:
            value_eur = cost_eur
            out.unpriced.append(ticker)
        else:
            value_eur = 0.0
            out.unpriced.append(ticker)

        line_unrealized = line_unrealized_pct = line_fx = line_local = line_discount = None
        if priced and cost_eur:
            line_unrealized = value_eur - cost_eur
            line_unrealized_pct = line_unrealized / cost_eur * 100.0
            out.unrealized_eur += line_unrealized
            out.unrealized_cost_eur += cost_eur
            if pos.discount_eur > EPSILON:
                line_discount = pos.discount_eur
                out.discount_eur += pos.discount_eur
            if pru:
                price_in_position = await fx.convert(price, quote.get("currency") or pos.currency, pos.currency)
                local_eur = None
                if price_in_position is not None:
                    line_local = (price_in_position - pru) * pos.quantity
                    local_eur = await fx.convert(line_local, pos.currency, "EUR")
                if local_eur is not None:
                    line_fx = line_unrealized - local_eur
                    out.fx_effect_eur += line_fx
        out.value_eur += value_eur
        out.lines.append(_line(ticker, pos, holdings_meta.get(ticker), quote, pru, cost_eur, priced, price, value_eur,
                               line_unrealized, line_unrealized_pct, line_local, line_fx, line_discount))
        _third_party_share(out.lines[-1], pos, out)
    return out
