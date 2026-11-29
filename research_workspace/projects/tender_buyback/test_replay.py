import json
import unittest
from decimal import Decimal as D
from pathlib import Path

from replay import break_even_acceptance, payoff, replay


class ReplayTests(unittest.TestCase):
    def test_premium_can_lose_money(self):
        self.assertEqual(payoff(100, D(400), D(450), D(380), 20, D(0)), D(-600))

    def test_whole_shares_and_costs(self):
        deal = json.loads((Path(__file__).parent / "data/genus_power_2026.json").read_text())
        rows = replay(deal, 100, [D("0.205")], D("25"))
        self.assertEqual(rows[0][2:4], (20, D("-503.00")))

    def test_break_even_fraction(self):
        self.assertEqual(break_even_acceptance(100, D(400), D(450), D(380), D(0)), D(2) / D(7))

    def test_invalid_allocation(self):
        with self.assertRaises(ValueError):
            payoff(100, D(400), D(450), D(380), 101, D(0))
