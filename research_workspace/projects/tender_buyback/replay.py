"""Replay a tender buyback with daily-price proxies and explicit scenarios."""
import argparse
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

ZERO = Decimal(0)
ONE = Decimal(1)


def payoff(shares, entry, offer, exit_price, accepted, costs):
    """Return P&L for an integer allocation and flat total costs."""
    if shares <= 0 or not 0 <= accepted <= shares:
        raise ValueError("Shares must be positive and accepted shares must be within the position.")
    if min(entry, offer, exit_price) <= ZERO or costs < ZERO:
        raise ValueError("Prices must be positive and costs nonnegative.")
    return accepted * offer + (shares - accepted) * exit_price - shares * entry - costs


def break_even_acceptance(shares, entry, offer, exit_price, costs):
    """Continuous accepted fraction needed to break even when offer exceeds exit."""
    if offer <= exit_price:
        return None
    return (entry + costs / shares - exit_price) / (offer - exit_price)


def replay(deal, shares, rates, costs, exit_prices=None):
    d = lambda key: date.fromisoformat(deal[key])
    if not (
        d("announced_on") < d("entry_date") < d("record_date")
        <= d("settled_on") < d("exit_date")
        and d("settled_on") <= d("results_published_on")
    ):
        raise ValueError("Deal dates violate the replay convention.")
    if not rates or any(not ZERO <= rate <= ONE for rate in rates):
        raise ValueError("Acceptance rates must be between 0 and 100%.")
    entry = Decimal(deal["entry_close"])
    offer = Decimal(deal["offer_price"])
    exits = exit_prices if exit_prices is not None else [Decimal(deal["exit_close"])]
    rows = []
    for exit_price in exits:
        for rate in rates:
            accepted = int(shares * rate)
            pnl = payoff(shares, entry, offer, exit_price, accepted, costs)
            rows.append((exit_price, rate, accepted, pnl, pnl / (shares * entry)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deal", type=Path, default=Path(__file__).parent / "data/genus_power_2026.json")
    parser.add_argument("--shares", type=int, default=100)
    parser.add_argument("--costs", type=Decimal, default=Decimal("0"), help="Total costs in INR")
    parser.add_argument("--rates", type=Decimal, nargs="+", default=[Decimal("0.2"), Decimal("0.4"), Decimal("0.6")])
    parser.add_argument("--exit-prices", type=Decimal, nargs="+", help="Optional hypothetical exit prices in INR")
    args = parser.parse_args()
    deal = json.loads(args.deal.read_text(encoding="utf-8"))
    try:
        rows = replay(deal, args.shares, args.rates, args.costs, args.exit_prices)
    except ValueError as exc:
        parser.error(str(exc))
    entry = Decimal(deal["entry_close"])
    offer = Decimal(deal["offer_price"])
    print(f"{deal['symbol']} | Entry close INR {entry} | Tender INR {offer}")
    print("Exit prices: " + ("user scenarios" if args.exit_prices else "historical close (hindsight)"))
    for exit_price, rate, accepted, pnl, ret in rows:
        print(f"Exit INR {exit_price} | {rate:.0%} scenario | {accepted} accepted | P&L INR {pnl:.2f} | return {ret:.2%}")
    for exit_price in sorted({row[0] for row in rows}):
        threshold = break_even_acceptance(args.shares, entry, offer, exit_price, args.costs)
        if threshold is not None:
            print(f"Exit INR {exit_price} | continuous break-even acceptance {threshold:.2%}")
    if "small_category_reserved" in deal:
        ratio = Decimal(deal["small_category_reserved"]) / Decimal(deal["small_category_tendered"])
        print(f"Published after settlement: small-category reservation / valid tenders = {ratio:.2%}")
        print("Category benchmark only. Individual acceptance can differ.")


if __name__ == "__main__":
    main()
