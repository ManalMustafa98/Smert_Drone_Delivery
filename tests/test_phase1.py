import os
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

from environment.grid import CityGrid, project_grid_cell, screen_to_grid
from gui.state import Configuration


class TopDownCoordinateTests(unittest.TestCase):
    def test_cell_centers_round_trip(self):
        origin = (410.0, 120.0)
        for col in range(14):
            for row in range(12):
                point = project_grid_cell((col, row), origin, 44.0, 22.0)
                self.assertEqual(
                    screen_to_grid(point, origin, 44.0, 22.0, 14, 12),
                    (col, row),
                )

    def test_point_outside_city_has_no_cell(self):
        self.assertIsNone(
            screen_to_grid((-500.0, -500.0), (0.0, 0.0), 40.0, 20.0, 14, 12)
        )

    def test_grid_coordinates_round_trip_after_rotation_and_aspect_scaling(self):
        origin = (410.0, 120.0)
        for rotation in (0, 45, 90, 180, 270):
            for tilt in (0.2, 0.5, 1.0):
                for col in range(16):
                    for row in range(14):
                        point = project_grid_cell(
                            (col, row), origin, 44.0, 44.0 * tilt, rotation
                        )
                        self.assertEqual(
                            screen_to_grid(
                                point, origin, 44.0, 44.0 * tilt,
                                16, 14, rotation,
                            ),
                            (col, row),
                        )


class MissionSelectionTests(unittest.TestCase):
    def setUp(self):
        self.city = CityGrid()
        self.config = Configuration()

    def test_buildings_and_restricted_cells_are_not_selectable(self):
        self.assertEqual((self.city.columns, self.city.rows), (16, 14))
        self.assertGreaterEqual(len(self.city.buildings), 13)
        self.assertIn("house", {building.kind for building in self.city.buildings})
        self.assertIn("warehouse", {building.kind for building in self.city.buildings})
        building_cells = set()
        for building in self.city.buildings:
            self.assertTrue(all(self.city.in_bounds(cell) for cell in building.cells()))
            self.assertTrue(all(not self.city.is_road(cell) for cell in building.cells()))
            self.assertTrue(building_cells.isdisjoint(building.cells()))
            building_cells.update(building.cells())

        building_cell = next(iter(self.city.buildings[0].cells()))
        restricted_cell = next(iter(self.city.restricted_zones[0].cells()))
        self.assertFalse(self.config.choose_location("pickup", building_cell, self.city)[0])
        self.assertFalse(self.config.choose_location("pickup", restricted_cell, self.city)[0])
        self.assertTrue(all(self.city.is_walkable(cell) for cell in self.city.trees))
        self.assertTrue(all(not self.city.is_road(cell) for cell in self.city.trees))

    def test_outside_and_identical_locations_are_rejected(self):
        self.assertFalse(self.config.choose_location("pickup", None, self.city)[0])
        valid_cell = next(
            (col, row)
            for row in range(self.city.rows)
            for col in range(self.city.columns)
            if self.city.is_walkable((col, row))
        )
        self.assertTrue(self.config.choose_location("pickup", valid_cell, self.city)[0])
        self.assertFalse(
            self.config.choose_location("dropoff", valid_cell, self.city)[0]
        )

    def test_reset_restores_initial_configuration(self):
        self.config.choose_location("pickup", (0, 0), self.city)
        self.config.package_weight = 5.5
        self.config.battery_capacity = 65
        self.config.weather = "Heavy Rain"
        self.config.moving_birds = True
        self.config.reset()
        self.assertEqual(self.config, Configuration())


class DashboardInteractionTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pygame
        from gui.dashboard import DronePlannerApp

        self.pygame = pygame
        self.app = DronePlannerApp()
        self.app._draw()

    def tearDown(self):
        self.pygame.quit()

    def test_weather_and_dynamic_visuals_render_when_enabled(self):
        self.app.config.weather = "Heavy Rain"
        self.app.config.wind_speed = 24
        self.app.config.wind_direction = "North-East"
        self.app.config.moving_birds = True
        self.app.config.other_drones = True
        self.app._draw()
        self.assertEqual(self.app.config.weather, "Heavy Rain")
        self.assertTrue(self.app.config.moving_birds)
        self.assertTrue(self.app.config.other_drones)

    def test_initial_drone_starts_at_a_walkable_map_corner(self):
        self.assertEqual(self.app.simulator.start_cell, (0, 0))
        self.assertEqual(self.app.simulator.position, (0.0, 0.0))
        self.assertTrue(self.app.city.is_walkable(self.app.simulator.start_cell))

    def test_camera_drag_rotates_without_breaking_location_selection(self):
        self.app._draw()
        start = self.app.map_view_rect.center
        self.app.camera_dragging = True
        self.app.last_camera_position = start
        self.app._handle_mouse_motion((start[0] + 40, start[1] - 50))
        self.app.camera_dragging = False
        self.app._draw()

        self.assertAlmostEqual(self.app.camera_rotation, 24.0)
        map_area = self.app.map_view_rect
        expected_ratio = (
            (map_area.width - 16) / self.app.city.columns
        ) / (
            (map_area.height - 16) / self.app.city.rows
        )
        self.assertAlmostEqual(self.app.tile_width / self.app.tile_height, expected_ratio)
        point = project_grid_cell(
            (13, 0), self.app.map_origin, self.app.tile_width,
            self.app.tile_height, self.app.camera_rotation,
        )
        self.app._set_selection_mode("pickup")
        self.app._handle_click((round(point[0]), round(point[1])))
        self.assertEqual(self.app.config.pickup, (13, 0))

    def test_map_fills_viewport_and_hover_reports_cell_and_route_costs(self):
        self.app._draw()
        map_panel = self.app._layout()["map"]
        self.assertEqual(
            self.app.map_view_rect,
            self.pygame.Rect(
                map_panel.x + 12, map_panel.y + 64,
                map_panel.width - 24, map_panel.height - 76,
            ),
        )
        map_corners = (
            self.app._project_vertex(-0.5, -0.5),
            self.app._project_vertex(self.app.city.columns - 0.5, -0.5),
            self.app._project_vertex(
                self.app.city.columns - 0.5, self.app.city.rows - 0.5
            ),
            self.app._project_vertex(-0.5, self.app.city.rows - 0.5),
        )
        self.assertGreater(
            max(point[0] for point in map_corners)
            - min(point[0] for point in map_corners),
            self.app.map_view_rect.width - 20,
        )
        self.assertGreater(
            max(point[1] for point in map_corners)
            - min(point[1] for point in map_corners),
            self.app.map_view_rect.height - 20,
        )

        building_cell = next(iter(self.app.city.buildings[0].cells()))
        building_details = self.app._hover_details(building_cell, False)
        self.assertIn("building", building_details[0].lower())
        self.assertIn("Step cost: unavailable", building_details)

        open_cell = (5, 4)
        open_details = self.app._hover_details(open_cell, True)
        self.assertTrue(
            any(line.startswith("Average adjacent step cost:") for line in open_details)
        )

        started, _ = self.app.simulator.start(
            (3, 3), (13, 0), self.app._mission_parameters()
        )
        self.assertTrue(started)
        route_cell = self.app.simulator.path[1]
        route_details = self.app._hover_details(route_cell, True)
        self.assertTrue(
            any(line.startswith("Active route step cost:") for line in route_details)
        )

    def test_comparison_keeps_ga_and_sa_but_omits_time_metrics(self):
        with patch.object(self.app, "_text", wraps=self.app._text) as draw_text:
            self.app._draw_comparison(self.pygame.Rect(0, 0, 320, 500))
        labels = [call.args[1] for call in draw_text.call_args_list]
        self.assertIn("Algorithm comparison", labels)
        self.assertIn("Genetic", labels)
        self.assertIn("Algorithm", labels)
        self.assertIn("Simulated", labels)
        self.assertIn("Annealing", labels)
        self.assertNotIn("Delivery time", labels)
        self.assertNotIn("Execution time", labels)
        with patch.object(self.app, "_text", wraps=self.app._text) as draw_text:
            self.app._draw_comparison(self.pygame.Rect(0, 0, 245, 500))
        narrow_labels = [call.args[1] for call in draw_text.call_args_list]
        self.assertIn("Comparison", narrow_labels)
        self.assertIn("Run Compare All to compare routes.", narrow_labels)

    def test_map_does_not_render_wind_badge(self):
        self.app.config.wind_speed = 24
        self.app.config.wind_direction = "North-East"
        with patch.object(self.app, "_text", wraps=self.app._text) as draw_text:
            self.app._draw()
        labels = [call.args[1] for call in draw_text.call_args_list]
        self.assertFalse(any(label.startswith("WIND ") for label in labels))

    def test_astar_controls_run_pause_resume_reset_and_render_results(self):
        from gui.dashboard import ROUTE_COLOR

        self.app.config.algorithm = "A* Search"
        self.app.config.choose_location("pickup", (0, 0), self.app.city)
        self.app.config.choose_location("dropoff", (13, 0), self.app.city)
        self.app._draw()
        self.assertIn("start", {key for key, _ in self.app.hitboxes})

        self.app._activate("start")
        self.assertEqual(self.app.simulator.status, "running")
        self.app._draw()
        self.assertIn("pause", {key for key, _ in self.app.hitboxes})
        self.app._activate("pause")
        self.assertEqual(self.app.simulator.status, "paused")
        self.app._draw()
        self.assertIn("resume", {key for key, _ in self.app.hitboxes})
        self.app._activate("resume")
        self.assertEqual(self.app.simulator.status, "running")

        self.app._activate("reset_sim")
        self.assertEqual(self.app.simulator.status, "idle")
        self.assertEqual(self.app.config.pickup, (0, 0))
        self.app._activate("start")
        dropoff_route = None
        for _ in range(500):
            self.app.simulator.update(0.1, self.app._mission_parameters())
            if self.app.simulator.carries_parcel and dropoff_route is None:
                dropoff_route = list(self.app.simulator.path)
                self.app._draw()
                with patch.object(
                    self.pygame.draw, "lines", wraps=self.pygame.draw.lines
                ) as draw_lines:
                    self.app._draw_route()
                route_lines = [
                    call for call in draw_lines.call_args_list
                    if call.args[1] == ROUTE_COLOR
                ]
                self.assertTrue(route_lines)
                ground_y = self.app._project_position(
                    self.app.simulator.position
                )
                self.assertEqual(route_lines[-1].args[3][0][1], round(ground_y[1]))
            if self.app.simulator.status in ("delivered", "aborted"):
                break
        self.assertIsNotNone(dropoff_route)
        self.assertEqual(dropoff_route[0], (0, 0))
        self.assertEqual(dropoff_route[-1], (13, 0))
        self.app._draw()
        self.assertEqual(self.app.simulator.status, "delivered")
        self.assertTrue(self.app.simulator.result.delivery_success)
        self.assertFalse(self.app.simulator.carries_parcel)

    def test_dropdown_selection_and_click_feedback(self):
        algorithm = next(
            rect for key, rect in self.app.hitboxes if key == "algorithm"
        )
        self.app._handle_click(algorithm.center)
        self.assertEqual(self.app.open_dropdown, "algorithm")
        self.assertTrue(self.app._control_highlighted("algorithm", algorithm))

        self.app._draw()
        genetic = next(
            rect for key, rect in self.app.hitboxes
            if key == "option:algorithm:Genetic Algorithm"
        )
        self.app._handle_click(genetic.center)
        self.assertEqual(self.app.config.algorithm, "Genetic Algorithm")
        self.assertIsNone(self.app.open_dropdown)
        self.assertEqual(
            self.app.clicked_control, "option:algorithm:Genetic Algorithm"
        )
        self.app.config.choose_location("pickup", (0, 0), self.app.city)
        self.app.config.choose_location("dropoff", (13, 0), self.app.city)
        self.app._activate("start")
        self.assertEqual(self.app.simulator.status, "running")
        self.assertEqual(self.app.simulator.params.algorithm, "Genetic Algorithm")
        with patch.object(self.app, "_text", wraps=self.app._text) as draw_text:
            self.app._draw_comparison(self.pygame.Rect(0, 0, 320, 500))
        comparison_labels = [call.args[1] for call in draw_text.call_args_list]
        self.assertIn("Algorithm results", comparison_labels)
        self.assertIn("Genetic", comparison_labels)
        self.assertNotIn("A*", comparison_labels)
        self.assertNotIn("Simulated", comparison_labels)
        self.assertIn("Running", comparison_labels)
        self.assertFalse(any(
            label.endswith((" m", "%")) for label in comparison_labels
        ))

        for _ in range(500):
            self.app._update_simulation(0.1)
            if self.app.simulator.status in ("delivered", "aborted"):
                break
        self.assertEqual(self.app.simulator.status, "delivered")
        result = self.app.simulator.result
        with patch.object(self.app, "_text", wraps=self.app._text) as draw_text:
            self.app._draw_comparison(self.pygame.Rect(0, 0, 320, 500))
        completed_labels = [call.args[1] for call in draw_text.call_args_list]
        self.assertIn(f"{result.distance_meters:.0f} m", completed_labels)
        self.assertIn(f"{result.route_cost:.2f}", completed_labels)
        self.assertIn(f"{result.battery_consumed_percent:.1f}%", completed_labels)
        self.assertIn("Done", completed_labels)

    def test_start_is_clickable_and_explains_missing_setup(self):
        self.assertIn("start", {key for key, _ in self.app.hitboxes})
        self.app._activate("start")
        self.assertEqual(self.app.simulator.status, "idle")
        self.assertIn("pickup and drop-off", self.app.notice)

        self.app.config.choose_location("pickup", (0, 0), self.app.city)
        self.app.config.choose_location("dropoff", (13, 0), self.app.city)
        self.app._activate("start")
        self.assertIn("Compare All 1/3", self.app.notice)
        self.assertEqual(self.app.simulator.status, "running")
        self.assertEqual(self.app.simulator.params.algorithm, "A* Search")
        self.assertEqual(
            set(self.app.simulator.planner_comparisons),
            {"A* Search", "Genetic Algorithm", "Simulated Annealing"},
        )
        with patch.object(self.app, "_text", wraps=self.app._text) as draw_text:
            self.app._draw_comparison(self.pygame.Rect(0, 0, 320, 500))
        comparison_labels = [call.args[1] for call in draw_text.call_args_list]
        self.assertIn("Battery used", comparison_labels)
        self.assertIn("Running", comparison_labels)
        self.assertEqual(comparison_labels.count("Queued"), 2)
        self.assertNotIn("Ready", comparison_labels)
        self.assertFalse(any(
            label.endswith((" m", "%")) for label in comparison_labels
        ))

    def test_compare_all_runs_each_planner_and_updates_the_header(self):
        self.app.config.choose_location("pickup", (0, 0), self.app.city)
        self.app.config.choose_location("dropoff", (13, 0), self.app.city)
        self.app._activate("start")

        for expected_index, algorithm in enumerate(
            ("A* Search", "Genetic Algorithm", "Simulated Annealing")
        ):
            self.assertTrue(self.app.compare_all_running)
            self.assertEqual(self.app.compare_all_index, expected_index)
            self.assertEqual(self.app.simulator.params.algorithm, algorithm)
            self.assertEqual(self.app.simulator.current_cell, (0, 0))
            self.assertEqual(self.app.simulator.traveled_cells, [(0, 0)])
            with patch.object(self.app, "_text", wraps=self.app._text) as draw_text:
                self.app._draw_header()
            header_labels = [call.args[1] for call in draw_text.call_args_list]
            self.assertIn(f"RUN {expected_index + 1}/3 • {algorithm}", header_labels)

            for _ in range(500):
                self.app._update_simulation(0.1)
                if (
                    not self.app.compare_all_running
                    or self.app.compare_all_index > expected_index
                ):
                    break
            self.assertIn(algorithm, self.app.compare_all_results)
            self.assertIsNone(self.app.compare_all_results[algorithm].error)

        self.assertFalse(self.app.compare_all_running)
        self.assertEqual(self.app.simulator.status, "delivered")
        self.assertIn("Compare All complete", self.app.notice)
        with patch.object(self.app, "_text", wraps=self.app._text) as draw_text:
            self.app._draw_comparison(self.pygame.Rect(0, 0, 320, 500))
        comparison_labels = [call.args[1] for call in draw_text.call_args_list]
        self.assertEqual(comparison_labels.count("Done"), 3)

    def test_simulated_annealing_selection_starts_mission(self):
        self.app.config.algorithm = "Simulated Annealing"
        self.app.config.choose_location("pickup", (0, 0), self.app.city)
        self.app.config.choose_location("dropoff", (13, 0), self.app.city)
        self.app._activate("start")
        self.assertEqual(self.app.simulator.status, "running")
        self.assertEqual(self.app.simulator.params.algorithm, "Simulated Annealing")

    def test_map_clicks_select_locations_and_reject_blocked_cells(self):
        from environment.grid import project_grid_cell

        self.app._set_selection_mode("pickup")
        self.app._draw()
        point = project_grid_cell(
            (0, 0), self.app.map_origin, self.app.tile_width, self.app.tile_height
        )
        self.app._handle_click((round(point[0]), round(point[1])))
        self.assertEqual(self.app.config.pickup, (0, 0))

        self.app._set_selection_mode("dropoff")
        self.app._draw()
        building_cell = next(iter(self.app.city.buildings[0].cells()))
        point = project_grid_cell(
            building_cell, self.app.map_origin, self.app.tile_width, self.app.tile_height
        )
        self.app._handle_click((round(point[0]), round(point[1])))
        self.assertIsNone(self.app.config.dropoff)
        self.assertIn("building", self.app.notice)

        self.app._draw()
        restricted_cell = next(iter(self.app.city.restricted_zones[0].cells()))
        point = project_grid_cell(
            restricted_cell, self.app.map_origin,
            self.app.tile_width, self.app.tile_height,
        )
        self.app._handle_click((round(point[0]), round(point[1])))
        self.assertIsNone(self.app.config.dropoff)
        self.assertIn("no-fly", self.app.notice)

        self.app._draw()
        self.app._handle_click(self.app.map_view_rect.topleft)
        self.assertIsNone(self.app.config.dropoff)
        self.assertIn("inside the city map", self.app.notice)

        self.app._draw()
        point = project_grid_cell(
            (13, 0), self.app.map_origin, self.app.tile_width, self.app.tile_height
        )
        self.app._handle_click((round(point[0]), round(point[1])))
        self.assertEqual(self.app.config.dropoff, (13, 0))

        self.app._set_selection_mode("pickup")
        self.app._draw()
        point = project_grid_cell(
            (13, 0), self.app.map_origin, self.app.tile_width, self.app.tile_height
        )
        self.app._handle_click((round(point[0]), round(point[1])))
        self.assertEqual(self.app.config.pickup, (0, 0))
        self.assertIn("must be different", self.app.notice)

    def test_settings_reset_and_resized_layout(self):
        weight = next(rect for key, rect in self.app.hitboxes if key == "weight")
        self.app._handle_click((weight.centerx, weight.centery))
        self.assertNotEqual(self.app.config.package_weight, 2.0)

        self.app._handle_wheel(-10, self.app.settings_viewport.center)
        self.app._draw()
        weather = next(rect for key, rect in self.app.hitboxes if key == "weather")
        self.assertTrue(self.app.settings_viewport.colliderect(weather))
        self.app._handle_click(weather.center)
        self.assertEqual(self.app.open_dropdown, "weather")
        self.app._draw()
        light_rain = next(
            rect for key, rect in self.app.hitboxes
            if key == "option:weather:Light Rain"
        )
        self.assertTrue(self.app.settings_viewport.colliderect(light_rain))
        self.app._handle_click(light_rain.center)
        self.app._draw()
        birds = next(rect for key, rect in self.app.hitboxes if key == "birds")
        self.assertTrue(self.app.settings_viewport.colliderect(birds))
        self.app._handle_click(birds.center)
        self.assertEqual(self.app.config.weather, "Light Rain")
        self.assertTrue(self.app.config.moving_birds)

        self.app._handle_wheel(-10, self.app.settings_viewport.center)
        self.app._draw()
        reset = next(rect for key, rect in self.app.hitboxes if key == "reset")
        self.assertTrue(self.app.settings_viewport.colliderect(reset))
        self.app._handle_click(reset.center)
        self.assertEqual(self.app.config, Configuration())
        setting_keys = {key for key, _ in self.app.hitboxes}
        self.assertIn("start", setting_keys)
        self.assertNotIn("pause", setting_keys)
        self.assertNotIn("resume", setting_keys)

        self.app.screen = self.pygame.display.set_mode((1200, 768), self.pygame.RESIZABLE)
        self.app._draw()
        panels = self.app._layout()
        self.assertGreater(panels["map"].width, 400)
        self.assertLessEqual(panels["compare"].right, 1200)
        self.app._handle_wheel(-10, (1000, 700))
        self.app._draw()
        self.assertEqual(panels["map"].top, panels["compare"].top)

    def test_auto_size_and_map_scale_at_common_resolutions(self):
        desktop_width, desktop_height = self.pygame.display.get_desktop_sizes()[0]
        initial_width, initial_height = self.app._initial_window_size()
        self.assertLessEqual(initial_width, desktop_width)
        self.assertLessEqual(initial_height, desktop_height)

        resolutions = (
            (1024, 768), (1366, 768), (1920, 1080), (1280, 800),
            (desktop_width, desktop_height),
        )
        for width, height in dict.fromkeys(resolutions):
            with self.subTest(resolution=(width, height)):
                self.app.screen = self.pygame.display.set_mode(
                    (width, height), self.pygame.RESIZABLE
                )
                self.app._draw()
                panels = self.app._layout()
                self.assertLessEqual(panels["map"].right, width)
                self.assertLessEqual(panels["compare"].right, width)
                self.assertGreater(self.app.tile_width, 1)
                self.assertEqual(panels["compare"].top, panels["map"].top)
                self.assertEqual(panels["compare"].height, panels["map"].height)
                self.assertLessEqual(
                    self.app.settings_content_height,
                    self.app.settings_viewport.height,
                )
                if height == 768:
                    self.assertGreaterEqual(
                        self.app.settings_content_height,
                        self.app.settings_viewport.height * 0.9,
                    )
                self.assertEqual(self.app.settings_scroll, 0)
                self.assertTrue(
                    all(
                        self.app.settings_viewport.contains(rect)
                        for _, rect in self.app.hitboxes
                    )
                )

                point = project_grid_cell(
                    (13, 0), self.app.map_origin,
                    self.app.tile_width, self.app.tile_height,
                )
                self.assertEqual(
                    screen_to_grid(
                        point, self.app.map_origin, self.app.tile_width,
                        self.app.tile_height, self.app.city.columns, self.app.city.rows,
                    ),
                    (13, 0),
                )
                self.app._set_selection_mode("pickup")
                self.app._handle_click((round(point[0]), round(point[1])))
                self.assertEqual(self.app.config.pickup, (13, 0))
                self.app.config.reset()

    def test_mouse_selection_uses_new_coordinates_after_resize_event(self):
        self.pygame.event.clear()
        self.app.selection_mode = "pickup"
        self.app.screen = self.pygame.display.set_mode((1024, 768), self.pygame.RESIZABLE)
        self.app._draw()

        self.app.screen = self.pygame.display.set_mode((1366, 768), self.pygame.RESIZABLE)
        self.app._draw()
        point = project_grid_cell(
            (13, 0), self.app.map_origin, self.app.tile_width, self.app.tile_height
        )

        self.app.screen = self.pygame.display.set_mode((1024, 768), self.pygame.RESIZABLE)
        self.pygame.event.post(
            self.pygame.event.Event(
                self.pygame.VIDEORESIZE, {"w": 1366, "h": 768}
            )
        )
        self.pygame.event.post(
            self.pygame.event.Event(
                self.pygame.MOUSEBUTTONDOWN,
                {"button": 1, "pos": (round(point[0]), round(point[1]))},
            )
        )
        self.pygame.event.post(self.pygame.event.Event(self.pygame.QUIT))
        self.app.run()
        self.assertEqual(self.app.config.pickup, (13, 0))

    def test_event_loop_starts_and_exits_cleanly(self):
        self.pygame.event.post(self.pygame.event.Event(self.pygame.QUIT))
        self.app.run()
        self.assertFalse(self.pygame.display.get_init())

    def test_right_mouse_drag_controls_camera_view(self):
        self.pygame.event.clear()
        start = self.app.map_view_rect.center
        end = (start[0] + 20, start[1] - 25)
        self.pygame.event.post(
            self.pygame.event.Event(
                self.pygame.MOUSEBUTTONDOWN, {"button": 3, "pos": start}
            )
        )
        self.pygame.event.post(
            self.pygame.event.Event(self.pygame.MOUSEMOTION, {"pos": end})
        )
        self.pygame.event.post(
            self.pygame.event.Event(
                self.pygame.MOUSEBUTTONUP, {"button": 3, "pos": end}
            )
        )
        self.pygame.event.post(self.pygame.event.Event(self.pygame.QUIT))
        self.app.run()

        self.assertAlmostEqual(self.app.camera_rotation, 12.0)

    def test_main_entry_point_renders_application(self):
        from gui.dashboard import DronePlannerApp

        def render_once(app):
            app._draw()
            self.pygame.quit()

        with patch.object(DronePlannerApp, "run", render_once):
            runpy.run_module("gui.main", run_name="__main__", alter_sys=True)
        self.assertFalse(self.pygame.display.get_init())

    def test_project_root_launcher_renders_application(self):
        from gui.dashboard import DronePlannerApp

        def render_once(app):
            app._draw()
            self.pygame.quit()

        entry_point = Path(__file__).resolve().parents[1] / "main.py"
        with patch.object(DronePlannerApp, "run", render_once):
            runpy.run_path(str(entry_point), run_name="__main__")
        self.assertFalse(self.pygame.display.get_init())


if __name__ == "__main__":
    unittest.main()
