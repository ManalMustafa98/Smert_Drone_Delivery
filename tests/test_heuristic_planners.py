import unittest

from algorithms.annealing import simulated_annealing_search
from algorithms.astart import astar_search
from algorithms.genetic import genetic_search
from algorithms.routes import NoSafeRouteError
from environment.constraints import movement_cost
from environment.grid import CityGrid


class HeuristicPlannerTests(unittest.TestCase):
    def setUp(self):
        self.city = CityGrid()
        self.planners = (
            genetic_search,
            simulated_annealing_search,
        )

    def test_planners_find_valid_routes_around_temporary_blocks(self):
        baseline = astar_search(self.city, (0, 0), (13, 0))
        blocked_cell = baseline.path[len(baseline.path) // 2]

        for planner in self.planners:
            with self.subTest(planner=planner.__name__):
                route = planner(
                    self.city,
                    (0, 0),
                    (13, 0),
                    weather="Light Rain",
                    wind_speed_kmh=24,
                    wind_direction="South",
                    package_weight_kg=2.0,
                    battery_budget_percent=85.0,
                    blocked_cells={blocked_cell},
                )
                self.assertEqual(route.path[0], (0, 0))
                self.assertEqual(route.path[-1], (13, 0))
                self.assertNotIn(blocked_cell, route.path)
                self.assertEqual(len(route.path), len(set(route.path)))
                self.assertTrue(all(self.city.is_walkable(cell) for cell in route.path))
                self.assertTrue(
                    all(
                        abs(first[0] - second[0]) + abs(first[1] - second[1]) == 1
                        for first, second in zip(route.path, route.path[1:])
                    )
                )
                self.assertLessEqual(route.energy_percent, 85.0)
                measured_cost = sum(
                    movement_cost(
                        first, second, "Light Rain", 24, "South", 2.0
                    ).route_cost
                    for first, second in zip(route.path, route.path[1:])
                )
                self.assertAlmostEqual(route.route_cost, measured_cost)

    def test_planners_reject_unsafe_conditions_and_insufficient_battery(self):
        for planner in self.planners:
            with self.subTest(planner=planner.__name__, case="rain"):
                with self.assertRaisesRegex(NoSafeRouteError, "Heavy rain"):
                    planner(
                        self.city, (5, 4), (6, 4), weather="Heavy Rain"
                    )
            with self.subTest(planner=planner.__name__, case="battery"):
                with self.assertRaisesRegex(NoSafeRouteError, "battery"):
                    planner(
                        self.city, (5, 4), (6, 4),
                        battery_budget_percent=0.1,
                    )


if __name__ == "__main__":
    unittest.main()
