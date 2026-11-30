"""Pygame dashboard rendering and interaction for the GUI package."""

from __future__ import annotations

from math import cos, radians, sin

import pygame

from environment.grid import (
    Building,
    Cell,
    CityGrid,
    Point,
    project_grid_cell,
    project_grid_vertex,
    screen_to_grid,
)
from environment.obstacles import ObstacleField
from simulation.mission import MissionParameters, MissionSimulator
from .state import Configuration

BG = (22, 28, 34)
PANEL = (34, 43, 51)
PANEL_LIGHT = (40, 51, 60)
ACCENT = (56, 163, 165)
TEXT = (226, 232, 240)
MUTED = (148, 163, 184)
BORDER = (54, 69, 79)
BLUE = (56, 189, 248)
ROUTE_COLOR = (35, 45, 50)
ROUTE_OUTLINE = (232, 235, 227)
GREEN = (34, 197, 94)
AMBER = (245, 158, 11)
RED = (239, 68, 68)
CITY_BASE = (197, 205, 198)
CITY_ROAD = (107, 119, 124)
CITY_PARK = (139, 165, 133)
CITY_GROUND = (180, 191, 183)
WIND_COLOR = (215, 224, 222)
BIRD_COLOR = (56, 76, 63)
BIRD_HIGHLIGHT = (213, 203, 169)
RAINFALL = {
    "Light Rain": (24, 115, 7),
    "Moderate Rain": (58, 175, 11),
    "Heavy Rain": (145, 255, 15),
}
DIRECTION_DEGREES = {
    "North": 0,
    "North-East": 45,
    "East": 90,
    "South-East": 135,
    "South": 180,
    "South-West": 225,
    "West": 270,
    "North-West": 315,
}

ALGORITHMS = ("A* Search", "Genetic Algorithm", "Simulated Annealing", "Compare All")
WEATHER_OPTIONS = ("Clear", "Light Rain", "Moderate Rain", "Heavy Rain")
DIRECTIONS = ("North", "North-East", "East", "South-East", "South", "South-West", "West", "North-West")
DROPDOWN_OPTIONS = {
    "algorithm": ALGORITHMS,
    "weather": WEATHER_OPTIONS,
    "wind_direction": DIRECTIONS,
}


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


class DronePlannerApp:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Smart Drone Delivery Planner")
        self.screen = pygame.display.set_mode(self._initial_window_size(), pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("segoeui", 15)
        self.small_font = pygame.font.SysFont("segoeui", 13)
        self.bold_font = pygame.font.SysFont("segoeui", 16, bold=True)
        self.heading_font = pygame.font.SysFont("segoeui", 20, bold=True)
        self.title_font = pygame.font.SysFont("segoeui", 24, bold=True)

        self.city = CityGrid()
        self.config = Configuration()
        self.obstacles = ObstacleField(self.city)
        self.simulator = MissionSimulator(self.city, self.obstacles)
        self.selection_mode: str | None = None
        self.open_dropdown: str | None = None
        self.clicked_control: str | None = None
        self.click_feedback_until = 0
        self.notice = "Select a pickup or drop-off button, then choose an open cell."
        self.notice_is_error = False
        self.hovered_cell: Cell | None = None
        self.page_scroll = 0
        self.settings_scroll = 0
        self.body_height = 0
        self.settings_content_height = 0
        self.hitboxes: list[tuple[str, pygame.Rect]] = []
        self.map_view_rect = pygame.Rect(0, 0, 0, 0)
        self.map_origin: Point = (0, 0)
        self.tile_width = 1.0
        self.tile_height = 1.0
        self.camera_rotation = 0.0
        self.camera_tilt = 0.5
        self.camera_dragging = False
        self.last_camera_position: tuple[int, int] | None = None
        self.active_slider: str | None = None

    @staticmethod
    def _initial_window_size() -> tuple[int, int]:
        desktop_sizes = pygame.display.get_desktop_sizes()
        if desktop_sizes:
            desktop_width, desktop_height = desktop_sizes[0]
        else:
            display_info = pygame.display.Info()
            desktop_width, desktop_height = display_info.current_w, display_info.current_h

        if desktop_width <= 0 or desktop_height <= 0:
            raise RuntimeError("Unable to detect the available display resolution.")
        return int(desktop_width * 0.9), int(desktop_height * 0.88)

    def _text(
        self, target: pygame.Surface, message: str, position: tuple[int, int],
        color: tuple[int, int, int] = TEXT, font: pygame.font.Font | None = None,
        max_width: int | None = None,
    ) -> pygame.Rect:
        selected_font = font or self.font
        rendered = selected_font.render(message, True, color)
        if max_width is not None and rendered.get_width() > max_width:
            while message and selected_font.size(message + "…")[0] > max_width:
                message = message[:-1]
            rendered = selected_font.render(message + "…", True, color)
        rect = target.blit(rendered, position)
        return rect

    def _control_highlighted(self, key: str, rect: pygame.Rect) -> bool:
        return (
            rect.collidepoint(pygame.mouse.get_pos())
            or (
                self.clicked_control == key
                and pygame.time.get_ticks() < self.click_feedback_until
            )
        )

    def _panel(self, rect: pygame.Rect, title: str, subtitle: str | None = None) -> None:
        pygame.draw.rect(self.screen, PANEL, rect, border_radius=5)
        pygame.draw.rect(self.screen, BORDER, rect, width=1, border_radius=5)
        self._text(self.screen, title, (rect.x + 17, rect.y + 13), TEXT, self.heading_font)
        if subtitle:
            self._text(
                self.screen, subtitle, (rect.x + 18, rect.y + 39), MUTED, self.small_font,
                rect.width - 36,
            )

    def _layout(self) -> dict[str, pygame.Rect]:
        width, height = self.screen.get_size()
        margin = int(_clamp(width * 0.012, 8, 20))
        gap = int(_clamp(width * 0.01, 8, 16))
        content_width = max(1, width - margin * 2)
        side_width = min(
            int(_clamp(width * 0.18, 190, 270)),
            max(130, content_width // 3),
        )
        narrow_layout = width < 1120
        if narrow_layout:
            map_width = max(1, content_width - side_width - gap)
            telemetry_width = content_width
        else:
            main_width = content_width - side_width - gap * 2
            map_width = round(main_width * 0.7)
            telemetry_width = main_width - map_width

        top_y = 88 - self.page_scroll
        row_height = int(_clamp(height * 0.78, 440, 760))
        settings_rect = pygame.Rect(margin, top_y, side_width, row_height)
        map_rect = pygame.Rect(settings_rect.right + gap, top_y, map_width, row_height)
        if narrow_layout:
            telemetry_rect = pygame.Rect(
                margin, top_y + row_height + gap, telemetry_width, 450
            )
            compare_y = telemetry_rect.bottom + gap
            self.body_height = (
                row_height + gap + telemetry_rect.height + gap + 280 + 30
            )
        else:
            telemetry_rect = pygame.Rect(
                map_rect.right + gap, top_y, telemetry_width, row_height
            )
            compare_y = top_y + row_height + gap
            self.body_height = row_height + gap + 280 + 30

        compare_rect = pygame.Rect(margin, compare_y, width - margin * 2, 280)
        self.page_scroll = int(_clamp(
            self.page_scroll, 0, max(0, self.body_height - (height - 88))
        ))
        return {
            "settings": settings_rect,
            "map": map_rect,
            "telemetry": telemetry_rect,
            "compare": compare_rect,
        }

    def _draw_header(self) -> None:
        width = self.screen.get_width()
        pygame.draw.rect(self.screen, PANEL, (0, 0, width, 72))
        pygame.draw.line(self.screen, BORDER, (0, 71), (width, 71))
        pygame.draw.polygon(self.screen, ACCENT, ((19, 27), (32, 32), (19, 38)))
        self._text(self.screen, "Smart Drone Delivery Planner", (43, 11), TEXT, self.title_font)
        self._text(
            self.screen, "Autonomous Navigation & Route Optimization",
            (44, 42), MUTED, self.small_font,
        )

    def _draw_settings(self, rect: pygame.Rect) -> None:
        title = "Settings" if rect.width < 220 else "Simulation settings"
        subtitle = "A* mission settings" if rect.width < 220 else "A* route planning and delivery simulation"
        self._panel(rect, title, subtitle)
        viewport = pygame.Rect(rect.x + 10, rect.y + 62, rect.width - 20, rect.height - 78)
        self.hitboxes = []
        parent_clip = self.screen.get_clip()
        self.screen.set_clip(viewport.clip(parent_clip))
        y = viewport.y + 8 - self.settings_scroll
        x = viewport.x + 8
        width = viewport.width - 16
        dropdown_menu: tuple[str, pygame.Rect, tuple[str, ...], str] | None = None
        mouse_position = pygame.mouse.get_pos()

        def section(label: str) -> None:
            nonlocal y
            self._text(self.screen, label.upper(), (x, y + 3), ACCENT, self.small_font)
            pygame.draw.line(self.screen, BORDER, (x, y + 23), (x + width, y + 23))
            y += 31

        def dropdown(key: str, label: str, value: str) -> None:
            nonlocal y, dropdown_menu
            self._text(self.screen, label, (x, y), MUTED, self.small_font)
            button = pygame.Rect(x, y + 20, width, 32)
            highlighted = self._control_highlighted(key, button)
            open_menu = self.open_dropdown == key
            fill = (43, 61, 68) if highlighted or open_menu else (28, 37, 44)
            border = ACCENT if highlighted or open_menu else BORDER
            pygame.draw.rect(self.screen, fill, button, border_radius=3)
            pygame.draw.rect(self.screen, border, button, width=1, border_radius=3)
            self._text(self.screen, value, (button.x + 10, button.y + 7), TEXT, self.font, button.width - 32)
            pygame.draw.lines(
                self.screen, MUTED, False,
                ((button.right - 20, button.y + 13), (button.right - 15, button.y + 18),
                 (button.right - 10, button.y + 13)), 2,
            )
            self.hitboxes.append((key, button))
            if open_menu:
                dropdown_menu = (key, button, DROPDOWN_OPTIONS[key], value)
            y += 60

        def action_button(
            key: str, label: str, accent: tuple[int, int, int] = ACCENT,
            enabled: bool = True,
        ) -> None:
            nonlocal y
            button = pygame.Rect(x, y, width, 34)
            highlighted = enabled and self._control_highlighted(key, button)
            fill = (
                (48, 77, 84) if highlighted
                else (37, 55, 62) if enabled
                else (30, 37, 42)
            )
            color = (90, 205, 204) if highlighted else accent if enabled else BORDER
            text_color = TEXT if enabled else (105, 117, 127)
            pygame.draw.rect(self.screen, fill, button, border_radius=3)
            pygame.draw.rect(self.screen, color, button, width=1, border_radius=3)
            self._text(self.screen, label, (button.x + 10, button.y + 8), text_color, self.small_font)
            if enabled:
                self.hitboxes.append((key, button))
            y += 40

        def slider(
            key: str, label: str, value_label: str, value: float,
            low: float, high: float, enabled: bool = True,
        ) -> None:
            nonlocal y
            self._text(self.screen, label, (x, y), MUTED, self.small_font)
            if width < 232:
                self._text(self.screen, value_label, (x, y + 17), TEXT, self.small_font)
                track_y = y + 37
                y += 11
            else:
                self._text(
                    self.screen, value_label, (x + width - 94, y), TEXT,
                    self.small_font, 94,
                )
                track_y = y + 26
            track = pygame.Rect(x + 2, track_y, width - 4, 8)
            highlighted = enabled and self._control_highlighted(key, track.inflate(0, 18))
            pygame.draw.rect(
                self.screen, (33, 54, 60) if highlighted else (19, 26, 31),
                track, border_radius=4,
            )
            ratio = (value - low) / (high - low)
            filled = pygame.Rect(track.x, track.y, max(3, int(track.width * ratio)), track.height)
            pygame.draw.rect(self.screen, ACCENT, filled, border_radius=4)
            knob_x = int(track.x + track.width * ratio)
            pygame.draw.circle(
                self.screen, (118, 226, 224) if highlighted else TEXT,
                (knob_x, track.centery), 7,
            )
            if enabled:
                self.hitboxes.append((key, track.inflate(0, 18)))
            y += 53

        def toggle(key: str, label: str, enabled: bool) -> None:
            nonlocal y
            button = pygame.Rect(x, y, width, 32)
            highlighted = self._control_highlighted(key, button)
            pygame.draw.rect(
                self.screen, (43, 61, 68) if highlighted else (28, 37, 44),
                button, border_radius=3,
            )
            pygame.draw.rect(
                self.screen, ACCENT if highlighted else BORDER,
                button, width=1, border_radius=3,
            )
            checkbox = pygame.Rect(button.x + 9, button.y + 8, 16, 16)
            pygame.draw.rect(self.screen, ACCENT if enabled else PANEL_LIGHT, checkbox, border_radius=2)
            if enabled:
                pygame.draw.lines(
                    self.screen, TEXT, False,
                    ((checkbox.x + 3, checkbox.y + 8), (checkbox.x + 7, checkbox.y + 12),
                     (checkbox.x + 13, checkbox.y + 4)), 2,
                )
            self._text(self.screen, label, (checkbox.right + 8, button.y + 7), TEXT, self.small_font)
            self.hitboxes.append((key, button))
            y += 38

        section("Algorithm")
        dropdown("algorithm", "Algorithm selection", self.config.algorithm)
        section("Mission configuration")
        can_change_mission = not self.simulator.is_active
        action_button("set_pickup", "Set Pickup Location", BLUE, can_change_mission)
        pickup_text = self._location_label(self.config.pickup)
        self._text(self.screen, pickup_text, (x + 2, y), MUTED, self.small_font, width)
        y += 22
        action_button("set_dropoff", "Set Drop-off Location", AMBER, can_change_mission)
        dropoff_text = self._location_label(self.config.dropoff)
        self._text(self.screen, dropoff_text, (x + 2, y), MUTED, self.small_font, width)
        y += 24
        slider(
            "weight", "Package weight",
            f"{self.config.package_weight:.1f} kg", self.config.package_weight,
            0.5, 8.0, can_change_mission,
        )
        slider(
            "battery", "Initial battery capacity",
            f"{self.config.battery_capacity}%", self.config.battery_capacity,
            20, 100, can_change_mission,
        )
        section("Weather")
        dropdown("weather", "Conditions", self.config.weather)
        slider("wind_speed", "Wind speed", f"{self.config.wind_speed} km/h", self.config.wind_speed, 0, 60)
        dropdown("wind_direction", "Wind direction", self.config.wind_direction)

        section("Dynamic obstacles")
        toggle("birds", "Enable moving birds", self.config.moving_birds)
        toggle("other_drones", "Enable other moving drones", self.config.other_drones)
        section("Simulation controls")
        status = self.simulator.status
        action_button(
            "start", "Start Simulation", BLUE,
            status in ("idle", "aborted"),
        )
        action_button("pause", "Pause", AMBER, status in ("running", "waiting"))
        action_button("resume", "Resume", GREEN, status == "paused")
        action_button("reset_sim", "Reset Simulation", ACCENT, status != "idle")
        action_button("reset", "Reset settings")
        self._text(
            self.screen, "Genetic Algorithm and Simulated Annealing are not implemented.",
            (x, y + 2), MUTED, self.small_font, width,
        )
        y += 24
        if dropdown_menu is not None:
            dropdown_key, button, options, selected_value = dropdown_menu
            menu_height = len(options) * 28
            menu_top = button.bottom
            if menu_top + menu_height > viewport.bottom:
                menu_top = button.top - menu_height
            if menu_top < viewport.top:
                menu_top = max(viewport.top, viewport.bottom - menu_height)
            menu = pygame.Rect(button.x, menu_top, button.width, menu_height)
            pygame.draw.rect(self.screen, (25, 34, 41), menu, border_radius=3)
            pygame.draw.rect(self.screen, ACCENT, menu, width=1, border_radius=3)
            for index, option in enumerate(options):
                option_rect = pygame.Rect(
                    menu.x + 1, menu.y + index * 28, menu.width - 2, 28
                )
                option_key = f"option:{dropdown_key}:{option}"
                highlighted = (
                    option_rect.collidepoint(mouse_position)
                    or (
                        self.clicked_control == option_key
                        and pygame.time.get_ticks() < self.click_feedback_until
                    )
                )
                selected = option == selected_value
                if highlighted or selected:
                    pygame.draw.rect(
                        self.screen,
                        (49, 80, 87) if highlighted else (39, 58, 65),
                        option_rect,
                    )
                self._text(
                    self.screen, option, (option_rect.x + 9, option_rect.y + 6),
                    TEXT if selected or highlighted else MUTED,
                    self.small_font, option_rect.width - 18,
                )
                self.hitboxes.append((option_key, option_rect))
        self.settings_content_height = max(0, y - (viewport.y + 8 - self.settings_scroll))
        self.settings_scroll = int(_clamp(
            self.settings_scroll, 0, max(0, self.settings_content_height - viewport.height)
        ))
        self.screen.set_clip(parent_clip)
        self.settings_viewport = viewport
        if self.settings_content_height > viewport.height:
            track = pygame.Rect(rect.right - 8, viewport.y + 4, 3, viewport.height - 8)
            pygame.draw.rect(self.screen, (22, 29, 34), track, border_radius=2)
            thumb_height = max(28, int(track.height * viewport.height / self.settings_content_height))
            scroll_range = self.settings_content_height - viewport.height
            thumb_y = track.y + int(
                (track.height - thumb_height) * self.settings_scroll / scroll_range
            )
            pygame.draw.rect(
                self.screen, MUTED,
                pygame.Rect(track.x, thumb_y, track.width, thumb_height), border_radius=2,
            )
        if self.selection_mode:
            mode = "PICKUP" if self.selection_mode == "pickup" else "DROP-OFF"
            self._text(
                self.screen, f"Map selection active: {mode} • Esc to cancel",
                (rect.x + 15, rect.bottom - 21), ACCENT, self.small_font,
                rect.width - 30,
            )

    def _location_label(self, cell: Cell | None) -> str:
        if cell is None:
            return "Not selected"
        return f"Selected grid: ({cell[0]}, {cell[1]})"

    def _draw_map(self, rect: pygame.Rect) -> None:
        self._panel(
            rect, "City environment",
            "Right-drag to rotate • up/down for top/side view",
        )
        right_label = f"{self.city.columns} × {self.city.rows} GRID"
        self._text(
            self.screen, right_label, (rect.right - 103, rect.y + 20), MUTED,
            self.small_font,
        )
        _, legend_rows = self._legend_layout(rect.width)
        legend_space = 40 + legend_rows * 20
        map_area = pygame.Rect(
            rect.x + 12, rect.y + 64, rect.width - 24,
            rect.height - 64 - legend_space - 20,
        )
        self.map_view_rect = map_area
        pygame.draw.rect(self.screen, (27, 38, 45), map_area, border_radius=3)
        pygame.draw.rect(self.screen, BORDER, map_area, width=1, border_radius=3)

        min_x, max_x, min_y, max_y = self._city_projection_bounds()
        width_scale = (map_area.width - 24) / max(1.0, max_x - min_x)
        height_scale = (map_area.height - 32) / max(1.0, max_y - min_y)
        self.tile_width = max(1.0, min(width_scale, height_scale))
        self.tile_height = self.tile_width * self.camera_tilt
        origin_x = map_area.centerx - (min_x + max_x) * self.tile_width / 2
        y_origin = map_area.centery - (min_y + max_y) * self.tile_width / 2
        self.map_origin = (origin_x, y_origin)

        for row in range(self.city.rows):
            for col in range(self.city.columns):
                cell = (col, row)
                center = self._project_position(cell)
                diamond = self._cell_polygon(cell)
                if self.city.is_road(cell):
                    color = CITY_ROAD
                elif cell in self.city.green_spaces:
                    color = CITY_PARK
                elif (col + row) % 4 == 0:
                    color = (188, 198, 190)
                else:
                    color = CITY_BASE
                pygame.draw.polygon(self.screen, color, diamond)
                pygame.draw.polygon(self.screen, (145, 158, 153), diamond, width=1)
                if self.city.is_road(cell):
                    if row in self.city.road_rows:
                        first = self._project_position(
                            (col - 0.25, row - 0.25)
                        )
                        second = self._project_position(
                            (col + 0.25, row + 0.25)
                        )
                    else:
                        first = self._project_position(
                            (col + 0.25, row - 0.25)
                        )
                        second = self._project_position(
                            (col - 0.25, row + 0.25)
                        )
                    pygame.draw.line(self.screen, (184, 176, 132), first, second, 1)

        self._draw_restricted_zones()
        ordered_buildings = sorted(
            self.city.buildings,
            key=lambda building: building.col + building.row + building.width + building.depth,
        )
        for building in ordered_buildings:
            self._draw_building(building)
        self._draw_restricted_zone_labels()
        self._draw_trees()
        self._draw_wind_indicator()
        self._draw_weather()
        self._draw_birds()
        self._draw_other_drones()
        self._draw_route()
        self._draw_location_marker(self.simulator.start_cell, "DEPOT", ACCENT)
        self._draw_delivery_drone()
        self._draw_location_marker(self.config.pickup, "PICKUP", BLUE)
        self._draw_location_marker(self.config.dropoff, "DROP-OFF", AMBER)
        self._draw_hover()
        self._draw_legend(rect)

    def _project_position(self, position: tuple[float, float]) -> Point:
        return project_grid_cell(
            position, self.map_origin, self.tile_width, self.tile_height,
            self.camera_rotation,
        )

    def _project_vertex(self, col: float, row: float) -> Point:
        return project_grid_vertex(
            col, row, self.map_origin, self.tile_width, self.tile_height,
            self.camera_rotation,
        )

    def _city_projection_bounds(self) -> tuple[float, float, float, float]:
        corners = (
            (-0.5, -0.5),
            (self.city.columns - 0.5, -0.5),
            (self.city.columns - 0.5, self.city.rows - 0.5),
            (-0.5, self.city.rows - 0.5),
        )
        points = [
            project_grid_vertex(
                col, row, (0.0, 0.0), 1.0, self.camera_tilt,
                self.camera_rotation,
            )
            for col, row in corners
        ]
        flight_height = max(
            1.25,
            max(building.height for building in self.city.buildings) / 46 + 0.3,
        )
        flight_points = [(x, y - flight_height - 0.25) for x, y in points]
        points.extend(flight_points)
        for building in self.city.buildings:
            left = building.col - 0.5
            top = building.row - 0.5
            right = building.col + building.width - 0.5
            bottom = building.row + building.depth - 0.5
            for col, row in (
                (left, top), (right, top), (right, bottom), (left, bottom)
            ):
                x, y = project_grid_vertex(
                    col, row, (0.0, 0.0), 1.0, self.camera_tilt,
                    self.camera_rotation,
                )
                points.append((x, y - building.height / 46))
        return (
            min(point[0] for point in points),
            max(point[0] for point in points),
            min(point[1] for point in points),
            max(point[1] for point in points),
        )

    def _cell_polygon(self, cell: Cell) -> tuple[Point, Point, Point, Point]:
        col, row = cell
        return (
            self._project_vertex(col - 0.5, row - 0.5),
            self._project_vertex(col + 0.5, row - 0.5),
            self._project_vertex(col + 0.5, row + 0.5),
            self._project_vertex(col - 0.5, row + 0.5),
        )

    def _draw_restricted_zones(self) -> None:
        overlay = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        for zone in self.city.restricted_zones:
            for col, row in zone.cells():
                cell = (col, row)
                polygon = self._cell_polygon(cell)
                pygame.draw.polygon(overlay, (*RED, 106), polygon)
                pygame.draw.polygon(overlay, (*RED, 235), polygon, width=2)
        self.screen.blit(overlay, (0, 0))

    def _draw_restricted_zone_labels(self) -> None:
        for zone in self.city.restricted_zones:
            cell = (
                zone.col + (zone.width - 1) // 2,
                zone.row + zone.depth // 2,
            )
            label_point = self._project_position(cell)
            label = self.small_font.render("NO-FLY", True, (255, 239, 239))
            label_bg = pygame.Rect(label_point[0] - 27, label_point[1] - 9, 54, 18)
            pygame.draw.rect(self.screen, (114, 30, 34), label_bg, border_radius=2)
            self.screen.blit(
                label,
                (label_bg.x + (label_bg.width - label.width) // 2, label_bg.y + 1),
            )

    def _building_corners(self, building: Building) -> list[Point]:
        left = building.col - 0.5
        top = building.row - 0.5
        right = building.col + building.width - 0.5
        bottom = building.row + building.depth - 0.5
        return [
            self._project_vertex(col, row)
            for col, row in ((left, top), (right, top), (right, bottom), (left, bottom))
        ]

    def _draw_building(self, building: Building) -> None:
        base = self._building_corners(building)
        height = round(building.height * self.tile_width / 46)
        roof = [(point[0], point[1] - height) for point in base]
        base_color = building.color
        left_color = tuple(max(0, component - 36) for component in base_color)
        right_color = tuple(max(0, component - 20) for component in base_color)
        pygame.draw.polygon(self.screen, left_color, (roof[1], roof[2], base[2], base[1]))
        pygame.draw.polygon(self.screen, right_color, (roof[2], roof[3], base[3], base[2]))
        pygame.draw.polygon(self.screen, base_color, roof)
        pygame.draw.polygon(self.screen, (211, 221, 220), roof, width=2)
        for start, end in ((1, 2), (2, 3)):
            if building.kind == "warehouse":
                self._draw_loading_bay(base[start], base[end], height)
            else:
                self._draw_wall_windows(base[start], base[end], height, start == 2)
        for corner in roof:
            pygame.draw.circle(self.screen, (222, 230, 229), (int(corner[0]), int(corner[1])), 2)
        if building.kind == "warehouse":
            vent_center = (
                round(sum(point[0] for point in roof) / 4),
                round(sum(point[1] for point in roof) / 4),
            )
            pygame.draw.rect(
                self.screen, (117, 132, 135),
                pygame.Rect(vent_center[0] - 5, vent_center[1] - 3, 10, 6),
            )
            pygame.draw.line(
                self.screen, (216, 223, 219),
                (vent_center[0] - 5, vent_center[1] - 4),
                (vent_center[0] + 5, vent_center[1] - 4), 1,
            )

    def _draw_wall_windows(self, start: Point, end: Point, height: int, narrower: bool) -> None:
        count = 2 if narrower else 3
        for row_index in range(max(2, min(4, height // 25))):
            vertical = 0.25 + row_index * 0.19
            for column_index in range(count):
                center_t = (column_index + 0.5) / count
                half_t = 0.11 if count == 2 else 0.085
                low_t = center_t - half_t
                high_t = center_t + half_t
                top_y = height * (1 - vertical) - 7
                bottom_y = top_y + 10
                points = []
                for t, rise in (
                    (low_t, top_y), (high_t, top_y),
                    (high_t, bottom_y), (low_t, bottom_y),
                ):
                    points.append((
                        start[0] + (end[0] - start[0]) * t,
                        start[1] + (end[1] - start[1]) * t - rise,
                    ))
                pygame.draw.polygon(self.screen, (98, 137, 151), points)
                pygame.draw.polygon(self.screen, (205, 216, 217), points, width=1)

    def _draw_loading_bay(self, start: Point, end: Point, height: int) -> None:
        points = []
        for t, rise in (
            (0.32, height * 0.62), (0.68, height * 0.62),
            (0.68, height * 0.12), (0.32, height * 0.12),
        ):
            points.append((
                start[0] + (end[0] - start[0]) * t,
                start[1] + (end[1] - start[1]) * t - rise,
            ))
        pygame.draw.polygon(self.screen, (91, 108, 111), points)
        pygame.draw.polygon(self.screen, (205, 211, 204), points, width=1)
        for divider in (0.42, 0.5, 0.58):
            x = start[0] + (end[0] - start[0]) * divider
            y_top = start[1] + (end[1] - start[1]) * divider - height * 0.62
            y_bottom = start[1] + (end[1] - start[1]) * divider - height * 0.12
            pygame.draw.line(self.screen, (143, 157, 157), (x, y_top), (x, y_bottom), 1)

    def _draw_trees(self) -> None:
        for cell in self.city.trees:
            center = self._project_position(cell)
            x, y = int(center[0]), int(center[1])
            pygame.draw.line(self.screen, (105, 92, 72), (x, y + 4), (x, y + 10), 3)
            radius = max(5, int(self.tile_width * 0.17))
            pygame.draw.circle(self.screen, (75, 120, 87), (x, y), radius)
            pygame.draw.circle(self.screen, (101, 146, 104), (x - 3, y - 3), max(3, radius - 3))

    def _draw_delivery_drone(self) -> None:
        center = self._project_position(self.simulator.position)
        if self.simulator.status != "idle":
            air_center = self._project_air_position(self.simulator.position)
            pygame.draw.line(
                self.screen, ROUTE_OUTLINE, center, air_center, 3,
            )
            pygame.draw.line(
                self.screen, ROUTE_COLOR, center, air_center, 1,
            )
        self._draw_quadcopter(center, ACCENT, self.simulator.carries_parcel)

    def _drone_flight_height(self) -> float:
        tallest_building = max(
            building.height * self.tile_width / 46
            for building in self.city.buildings
        )
        return max(
            self.tile_width * 1.25, tallest_building + self.tile_width * 0.3
        )

    def _project_air_position(
        self, position: tuple[float, float], size_factor: float = 1.0,
    ) -> Point:
        ground_x, ground_y = self._project_position(position)
        return ground_x, ground_y - self._drone_flight_height() * size_factor

    def _draw_route(self) -> None:
        if self.simulator.status == "idle":
            return
        parent_clip = self.screen.get_clip()
        self.screen.set_clip(self.map_view_rect.clip(parent_clip))

        def draw_route_line(points: list[Point], width: int) -> None:
            rounded_points = [(round(x), round(y)) for x, y in points]
            pygame.draw.lines(
                self.screen, ROUTE_OUTLINE, False, rounded_points, width + 2,
            )
            pygame.draw.lines(
                self.screen, ROUTE_COLOR, False, rounded_points, width,
            )

        traveled = [
            self._project_air_position(cell)
            for cell in self.simulator.traveled_cells
        ]
        if len(traveled) > 1:
            draw_route_line(traveled, 4)
        if self.simulator.path:
            current = self._project_air_position(self.simulator.position)
            points = [current]
            points.extend(
                self._project_air_position(cell)
                for cell in self.simulator.path[self.simulator.path_index + 1:]
            )
            if len(points) > 1:
                draw_route_line(points, 5)
        self.screen.set_clip(parent_clip)

    def _obstacle_display_time(self) -> float:
        if self.simulator.status == "idle":
            return pygame.time.get_ticks() / 1000 * 30
        return self.simulator.elapsed_seconds

    def _draw_other_drones(self) -> None:
        if not self.config.other_drones:
            return
        for obstacle in self.obstacles.obstacles_at(
            self._obstacle_display_time(), self.config.moving_birds,
            self.config.other_drones,
        ):
            if obstacle.kind != "drone":
                continue
            center = self._project_position(obstacle.position)
            self._draw_quadcopter(center, obstacle.color, False, 0.72)

    def _draw_quadcopter(
        self,
        ground_point: Point,
        color: tuple[int, int, int],
        carries_parcel: bool,
        size_factor: float = 1.0,
    ) -> None:
        scale = max(0.7, self.tile_width / 46) * size_factor
        ground_x, ground_y = ground_point
        x = int(ground_x)
        flight_height = self._drone_flight_height() * size_factor
        arm_x = max(9, round(self.tile_width * 0.3 * size_factor))
        arm_y = max(5, round(arm_x * 0.55))
        y = int(ground_y - flight_height)
        rotor_points = (
            (x - arm_x, y - arm_y), (x + arm_x, y - arm_y),
            (x - arm_x, y + arm_y), (x + arm_x, y + arm_y),
        )

        pygame.draw.ellipse(
            self.screen, (90, 101, 96),
            pygame.Rect(x - arm_x - 8, int(ground_y - 4), arm_x * 2 + 16, 9),
        )
        for rotor_x, rotor_y in rotor_points:
            pygame.draw.line(self.screen, (39, 54, 57), (x, y), (rotor_x, rotor_y), 3)
            pygame.draw.ellipse(
                self.screen, (33, 49, 52),
                pygame.Rect(rotor_x - 7 * scale, rotor_y - 2 * scale, 14 * scale, 4 * scale),
                2,
            )
            pygame.draw.circle(
                self.screen, color, (rotor_x, rotor_y), max(3, round(3 * scale))
            )

        body = (
            (x, y - 5 * scale), (x + 9 * scale, y),
            (x, y + 5 * scale), (x - 9 * scale, y),
        )
        pygame.draw.polygon(self.screen, (42, 59, 62), body)
        pygame.draw.polygon(self.screen, color, body, width=2)
        pygame.draw.circle(self.screen, (222, 231, 227), (x, y), max(2, round(2 * scale)))

        if carries_parcel:
            box_top = int(y + 8 * scale)
            box_width = max(14, round(18 * scale))
            box_height = max(12, round(13 * scale))
            pygame.draw.line(self.screen, (48, 62, 64), (x, y + 5), (x, box_top), 2)
            top = (
                (x, box_top - 4 * scale),
                (x + box_width / 2, box_top - 1 * scale),
                (x, box_top + 2 * scale),
                (x - box_width / 2, box_top - 1 * scale),
            )
            front = (
                top[3], top[2],
                (top[2][0], top[2][1] + box_height),
                (top[3][0], top[3][1] + box_height),
            )
            side = (
                top[2], top[1],
                (top[1][0], top[1][1] + box_height),
                (top[2][0], top[2][1] + box_height),
            )
            pygame.draw.polygon(self.screen, (188, 143, 88), front)
            pygame.draw.polygon(self.screen, (153, 111, 67), side)
            pygame.draw.polygon(self.screen, (218, 180, 124), top)
            pygame.draw.polygon(self.screen, (91, 77, 60), front, width=1)
            pygame.draw.polygon(self.screen, (91, 77, 60), side, width=1)
            pygame.draw.line(
                self.screen, (237, 211, 165),
                (x, box_top), (x, box_top + box_height), 2,
            )

    def _draw_birds(self) -> None:
        if not self.config.moving_birds:
            return
        seconds = pygame.time.get_ticks() / 1000
        scale = max(0.8, self.tile_width / 46)
        for index, obstacle in enumerate(self.obstacles.obstacles_at(
            self._obstacle_display_time(), self.config.moving_birds,
            self.config.other_drones,
        )):
            if obstacle.kind != "bird":
                continue
            ground = self._project_position(obstacle.position)
            x = round(ground[0])
            y = round(ground[1] - self.map_view_rect.height * 0.22)
            y += int(4 * sin(seconds * 2.4 + index))
            flap = int(7 * sin(seconds * 9 + index * 2))
            wing = max(12, round(19 * scale))
            pygame.draw.ellipse(
                self.screen, BIRD_COLOR,
                pygame.Rect(x - 4 * scale, y - 2 * scale, 9 * scale, 6 * scale),
            )
            pygame.draw.lines(
                self.screen, BIRD_COLOR, False,
                ((x - 2 * scale, y), (x - wing, y - 10 * scale - flap),
                 (x - wing * 1.45, y - 4 * scale - flap)),
                max(3, round(4 * scale)),
            )
            pygame.draw.lines(
                self.screen, BIRD_COLOR, False,
                ((x + 2 * scale, y), (x + wing, y - 10 * scale - flap),
                 (x + wing * 1.45, y - 4 * scale - flap)),
                max(3, round(4 * scale)),
            )
            pygame.draw.line(
                self.screen, BIRD_HIGHLIGHT,
                (x - 2 * scale, y),
                (x - wing, y - 10 * scale - flap), 1,
            )
            pygame.draw.line(
                self.screen, BIRD_HIGHLIGHT,
                (x + 2 * scale, y),
                (x + wing, y - 10 * scale - flap), 1,
            )
            pygame.draw.circle(
                self.screen, BIRD_HIGHLIGHT,
                (int(x), int(y)), max(1, round(1.5 * scale)),
            )

    def _draw_weather(self) -> None:
        rainfall = RAINFALL.get(self.config.weather)
        if rainfall is None:
            return

        area = self.map_view_rect
        seconds = pygame.time.get_ticks() / 1000
        count, fall_speed, drop_length = rainfall
        layer = pygame.Surface(area.size, pygame.SRCALPHA)
        for index in range(count):
            x = (index * 47 + int(seconds * fall_speed * 0.18)) % area.width
            y = (index * 71 + int(seconds * fall_speed)) % area.height
            pygame.draw.line(
                layer, (133, 190, 213, 155),
                (x, y), (x - 2, y + drop_length), 1,
            )
        self.screen.blit(layer, area.topleft)

        cloud_x = area.right - 77
        cloud_y = area.y + 37
        pygame.draw.ellipse(
            self.screen, (105, 124, 137),
            pygame.Rect(cloud_x - 34, cloud_y - 7, 62, 22),
        )
        pygame.draw.circle(self.screen, (130, 149, 161), (cloud_x - 18, cloud_y - 7), 12)
        pygame.draw.circle(self.screen, (137, 155, 167), (cloud_x, cloud_y - 11), 15)
        pygame.draw.circle(self.screen, (113, 132, 145), (cloud_x + 17, cloud_y - 5), 11)
        cloud_label = pygame.Rect(cloud_x - 49, cloud_y + 9, 98, 18)
        pygame.draw.rect(self.screen, (31, 45, 54), cloud_label, border_radius=2)
        self._text(
            self.screen, self.config.weather.upper(),
            (cloud_label.x + 5, cloud_label.y + 2), TEXT, self.small_font,
            cloud_label.width - 10,
        )

    def _draw_wind_indicator(self) -> None:
        area = self.map_view_rect
        badge = pygame.Rect(area.x + 10, area.y + 10, 185, 36)
        pygame.draw.rect(self.screen, (31, 45, 51), badge, border_radius=3)
        pygame.draw.rect(self.screen, (92, 116, 121), badge, width=1, border_radius=3)
        short_direction = {
            "North": "N", "North-East": "NE", "East": "E",
            "South-East": "SE", "South": "S", "South-West": "SW",
            "West": "W", "North-West": "NW",
        }[self.config.wind_direction]
        self._text(
            self.screen, f"WIND {self.config.wind_speed} km/h {short_direction}",
            (badge.x + 8, badge.y + 11), TEXT, self.small_font, 116,
        )

        angle = radians(
            DIRECTION_DEGREES[self.config.wind_direction] + self.camera_rotation
        )
        center = (badge.right - 18, badge.centery)
        direction = (sin(angle), -cos(angle))
        tip = (center[0] + direction[0] * 10, center[1] + direction[1] * 10)
        pygame.draw.line(self.screen, WIND_COLOR, center, tip, 2)
        for turn in (-2.45, 2.45):
            wing_x = direction[0] * cos(turn) - direction[1] * sin(turn)
            wing_y = direction[0] * sin(turn) + direction[1] * cos(turn)
            pygame.draw.line(
                self.screen, WIND_COLOR, tip,
                (tip[0] + wing_x * 6, tip[1] + wing_y * 6), 2,
            )

    def _draw_location_marker(self, cell: Cell | None, label: str, color: tuple[int, int, int]) -> None:
        if cell is None:
            return
        center = self._project_position(cell)
        x, y = int(center[0]), int(center[1])
        pygame.draw.polygon(self.screen, (*color, 65), self._cell_polygon(cell), width=3)
        pygame.draw.line(self.screen, color, (x, y - 4), (x, y - 17), 3)
        pygame.draw.circle(self.screen, color, (x, y - 20), 8)
        icon = {"PICKUP": "P", "DROP-OFF": "D", "DEPOT": "H"}[label]
        glyph = self.bold_font.render(icon, True, BG)
        self.screen.blit(glyph, (x - glyph.get_width() // 2, y - 29))
        tag_width = {"PICKUP": 70, "DROP-OFF": 86, "DEPOT": 70}[label]
        tag = pygame.Rect(x - tag_width // 2, y - 46, tag_width, 17)
        pygame.draw.rect(self.screen, (26, 34, 39), tag, border_radius=2)
        self._text(self.screen, label, (tag.x + 4, tag.y + 2), color, self.small_font, tag.width - 8)

    def _draw_hover(self) -> None:
        if self.hovered_cell is None:
            return
        center = self._project_position(self.hovered_cell)
        color = ACCENT if self.city.is_walkable(self.hovered_cell) else RED
        pygame.draw.polygon(
            self.screen, color, self._cell_polygon(self.hovered_cell), width=3
        )
        col, row = self.hovered_cell
        text = f"Grid ({col}, {row}) • {'valid' if self.city.is_walkable(self.hovered_cell) else 'blocked'}"
        self._text(self.screen, text, (self.map_view_rect.x + 8, self.map_view_rect.bottom - 21), TEXT, self.small_font)

    def _legend_layout(self, width: int) -> tuple[int, int]:
        columns = 6 if width >= 660 else 4 if width >= 470 else 3
        items = 14
        return columns, (items + columns - 1) // columns

    def _draw_legend(self, rect: pygame.Rect) -> None:
        columns, rows = self._legend_layout(rect.width)
        y = rect.bottom - (50 + (rows - 1) * 20)
        x = rect.x + 17
        self._text(self.screen, "MAP LEGEND", (x, y), MUTED, self.small_font)
        y += 25
        items = (
            ("Homes / offices", (154, 168, 172)),
            ("Warehouse", (165, 169, 163)),
            ("Road", CITY_ROAD),
            ("Tree / park", CITY_PARK),
            ("No-fly zone", RED),
            ("Pickup", BLUE),
            ("Drop-off", AMBER),
            ("Drone depot", ACCENT),
            ("Delivery drone", ACCENT),
            ("Other drones", (206, 153, 78)),
            ("Birds", BIRD_COLOR),
            ("Rain / cloud", (130, 149, 161)),
            ("Wind direction", WIND_COLOR),
            ("A* route", ROUTE_COLOR),
        )
        gap = (rect.width - 34) / columns
        for index, (label, color) in enumerate(items):
            row, column = divmod(index, columns)
            item_x = x + column * gap
            item_y = y + row * 20
            pygame.draw.rect(self.screen, color, (item_x, item_y + 3, 10, 10), border_radius=2)
            self._text(
                self.screen, label, (int(item_x + 15), item_y), MUTED,
                self.small_font, int(gap - 18),
            )

    def _draw_telemetry(self, rect: pygame.Rect) -> None:
        status = self.simulator.status
        subtitle = "Live simulation values" if status != "idle" else "Awaiting an A* mission"
        self._panel(rect, "Live telemetry", subtitle)
        x = rect.x + 16
        width = rect.width - 32
        y = rect.y + 72

        def group(title: str) -> None:
            nonlocal y
            self._text(self.screen, title.upper(), (x, y), ACCENT, self.small_font)
            y += 23

        def row(label: str, value: str, value_color: tuple[int, int, int] = TEXT) -> None:
            nonlocal y
            self._text(self.screen, label, (x, y), MUTED, self.small_font, width * 0.53)
            self._text(
                self.screen, value, (x + int(width * 0.52), y), value_color,
                self.small_font, int(width * 0.48),
            )
            y += 27

        group("Mission configuration")
        row("Pickup", self._location_label(self.config.pickup))
        row("Drop-off", self._location_label(self.config.dropoff))
        pygame.draw.line(self.screen, BORDER, (x, y + 1), (x + width, y + 1))
        y += 17
        group("Live readings")
        battery = (
            self.config.battery_capacity
            if status == "idle" else self.simulator.battery_remaining
        )
        row("Battery remaining", f"{battery:.1f}%")
        row("Package weight", f"{self.config.package_weight:.1f} kg")
        row("Weather", self.config.weather)
        row(
            "Wind",
            f"{self.config.wind_speed} km/h {self.config.wind_direction}",
        )
        pygame.draw.line(self.screen, BORDER, (x, y + 1), (x + width, y + 1))
        y += 17
        group("Simulation metrics")
        position = self.simulator.position
        position_label = (
            "Not started" if status == "idle"
            else f"({position[0]:.1f}, {position[1]:.1f})"
        )
        status_label = {
            "idle": "Ready",
            "running": "In flight",
            "paused": "Paused",
            "waiting": "Waiting safely",
            "delivered": "Delivered",
            "aborted": "Aborted",
        }[status]
        row("Drone position", position_label, MUTED if status == "idle" else TEXT)
        row(
            "Delivery status", status_label,
            GREEN if status == "delivered" else AMBER if status in ("running", "waiting") else TEXT,
        )
        row(
            "Distance travelled",
            "N/A" if status == "idle" else f"{self.simulator.distance_meters:.0f} m",
            MUTED if status == "idle" else TEXT,
        )
        row(
            "Delivery time",
            "N/A" if status == "idle" else f"{self.simulator.elapsed_seconds / 60:.1f} min",
            MUTED if status == "idle" else TEXT,
        )
        row(
            "Replannings",
            "N/A" if status == "idle" else str(self.simulator.replanning_count),
            MUTED if status == "idle" else TEXT,
        )
        remaining = max(20, rect.bottom - 20 - y)
        explanation = "Bird and drone tracks use the grid and can trigger safe route replanning."
        self._draw_wrapped_text(explanation, x, y + 6, width, remaining, MUTED)

    def _draw_wrapped_text(
        self, message: str, x: int, y: int, width: int, height: int,
        color: tuple[int, int, int],
    ) -> None:
        words = message.split()
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if self.small_font.size(candidate)[0] > width and current:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        for line in lines[:max(1, height // 18)]:
            self._text(self.screen, line, (x, y), color, self.small_font, width)
            y += 18

    def _draw_comparison(self, rect: pygame.Rect) -> None:
        self._panel(
            rect, "Algorithm performance comparison",
            "Measured A* results • other algorithms are not implemented.",
        )
        columns = (
            ("Metric", 0.36),
            ("A* Search", 0.20),
            ("Genetic Algorithm", 0.24),
            ("Simulated Annealing", 0.20),
        )
        x = rect.x + 17
        total_width = rect.width - 34
        y = rect.y + 69
        heights = 24
        xpos = x
        for label, fraction in columns:
            self._text(self.screen, label, (xpos, y), TEXT, self.bold_font, int(total_width * fraction) - 8)
            xpos += int(total_width * fraction)
        pygame.draw.line(self.screen, BORDER, (x, y + heights), (rect.right - 17, y + heights))
        result = self.simulator.result
        if self.simulator.status == "idle":
            success_label = "Pending"
            a_star_values = ("Pending",) * 7
        else:
            success_label = (
                "Yes" if result.delivery_success
                else "Pending" if self.simulator.status in ("running", "paused", "waiting")
                else "No"
            )
            a_star_values = (
                f"{result.distance_meters:.0f} m",
                f"{result.route_cost:.2f}",
                f"{result.battery_consumed_percent:.1f}%",
                f"{result.planner_time_seconds:.4f} s",
                f"{result.delivery_time_minutes:.1f} min",
                str(result.replanning_count),
                str(result.collisions),
            )
        metric_names = (
            "Distance travelled", "Route cost", "Battery consumed",
            "Execution time", "Delivery time", "Replanning count", "Collisions",
        )
        metrics = tuple(
            (name, value, "—", "—")
            for name, value in zip(metric_names, a_star_values)
        ) + (("Delivery success", success_label, "—", "—"),)
        y += heights + 1
        row_height = 21
        for row_index, values in enumerate(metrics):
            xpos = x
            for value, (_, fraction) in zip(values, columns):
                self._text(
                    self.screen, value, (xpos, y + 2),
                    MUTED if value == "—" or value == "Pending" else TEXT,
                    self.small_font, int(total_width * fraction) - 8,
                )
                xpos += int(total_width * fraction)
            if row_index % 2 == 0:
                pygame.draw.line(
                    self.screen, (43, 54, 62),
                    (x, y + row_height), (rect.right - 17, y + row_height),
                )
            y += row_height

    def _draw_footer(self) -> None:
        width, height = self.screen.get_size()
        if self.notice:
            color = RED if self.notice_is_error else ACCENT
            message = f"Mouse wheel scrolls dashboard • {self.notice}"
            label = f"{message}    •    Esc cancels location selection"
            self._text(self.screen, label, (20, height - 23), color, self.small_font, width - 40)
        pygame.draw.rect(self.screen, (19, 24, 29), (0, height - 4, width, 4))

    def _draw(self) -> None:
        self.screen.fill(BG)
        self._draw_header()
        panels = self._layout()
        width, height = self.screen.get_size()
        self.screen.set_clip(pygame.Rect(0, 72, width, max(0, height - 100)))
        self._draw_settings(panels["settings"])
        self._draw_map(panels["map"])
        self._draw_telemetry(panels["telemetry"])
        self._draw_comparison(panels["compare"])
        self.screen.set_clip(None)
        self._draw_footer()
        pygame.display.flip()

    def _set_slider(self, key: str, mouse_x: int, rect: pygame.Rect) -> None:
        if self.simulator.is_active and key in ("weight", "battery"):
            return
        ratio = _clamp((mouse_x - rect.left) / max(1, rect.width), 0, 1)
        if key == "weight":
            value = round((0.5 + ratio * 7.5) * 10) / 10
            if value != self.config.package_weight:
                self.config.package_weight = value
        elif key == "battery":
            value = int(round((20 + ratio * 80) / 5) * 5)
            if value != self.config.battery_capacity:
                self.config.battery_capacity = int(_clamp(value, 20, 100))
        elif key == "wind_speed":
            value = int(round(ratio * 60))
            if value != self.config.wind_speed:
                self.config.wind_speed = value

    def _set_selection_mode(self, mode: str) -> None:
        self.selection_mode = mode
        label = "pickup" if mode == "pickup" else "drop-off"
        self.notice = f"Click an open city cell to set the {label} location."
        self.notice_is_error = False

    def _attempt_location(self, cell: Cell | None) -> None:
        if self.selection_mode is None:
            return
        mode = self.selection_mode
        success, message = self.config.choose_location(mode, cell, self.city)
        self.notice = message
        self.notice_is_error = not success
        if success:
            self.selection_mode = None

    def _mission_parameters(self) -> MissionParameters:
        return MissionParameters(
            package_weight_kg=self.config.package_weight,
            battery_capacity_percent=float(self.config.battery_capacity),
            weather=self.config.weather,
            wind_speed_kmh=self.config.wind_speed,
            wind_direction=self.config.wind_direction,
            birds_enabled=self.config.moving_birds,
            drones_enabled=self.config.other_drones,
        )

    def _activate(self, key: str) -> None:
        if key.startswith("option:"):
            _, dropdown_key, value = key.split(":", 2)
            if self.simulator.is_active and dropdown_key == "algorithm":
                self.notice = "Algorithm selection is locked during delivery."
                self.notice_is_error = True
                return
            if dropdown_key == "algorithm":
                self.config.algorithm = value
            elif dropdown_key == "weather":
                self.config.weather = value
            elif dropdown_key == "wind_direction":
                self.config.wind_direction = value
            else:
                return
            self.open_dropdown = None
            self.notice = f"{dropdown_key.replace('_', ' ').capitalize()} set to {value}."
            self.notice_is_error = False
            return
        if self.simulator.is_active and key in (
            "algorithm", "set_pickup", "set_dropoff",
        ):
            self.notice = "Algorithm and mission locations are locked during delivery."
            self.notice_is_error = True
            return
        if key in DROPDOWN_OPTIONS:
            self.open_dropdown = None if self.open_dropdown == key else key
            return
        if key == "set_pickup":
            self._set_selection_mode("pickup")
            return
        elif key == "set_dropoff":
            self._set_selection_mode("dropoff")
            return
        elif key == "birds":
            self.config.moving_birds = not self.config.moving_birds
            message = f"Moving birds {'enabled' if self.config.moving_birds else 'disabled'}."
        elif key == "other_drones":
            self.config.other_drones = not self.config.other_drones
            message = f"Other moving drones {'enabled' if self.config.other_drones else 'disabled'}."
        elif key == "start":
            if self.config.pickup is None or self.config.dropoff is None:
                self.notice = "Set both pickup and drop-off locations before starting."
                self.notice_is_error = True
                return
            if self.config.algorithm != "A* Search":
                self.notice = "Select A* Search to start; automatic algorithm selection is not implemented."
                self.notice_is_error = True
                return
            success, message = self.simulator.start(
                self.config.pickup, self.config.dropoff, self._mission_parameters()
            )
            self.notice = message
            self.notice_is_error = not success
            return
        elif key == "pause":
            self.simulator.pause()
            self.notice = self.simulator.message
            self.notice_is_error = False
            return
        elif key == "resume":
            self.simulator.resume()
            self.notice = self.simulator.message
            self.notice_is_error = False
            return
        elif key == "reset_sim":
            self.simulator.reset()
            self.notice = "Simulation reset; mission settings and locations were kept."
            self.notice_is_error = False
            return
        elif key == "reset":
            self.simulator.reset()
            self.config.reset()
            self.selection_mode = None
            self.settings_scroll = 0
            self.camera_rotation = 0.0
            self.camera_tilt = 0.5
            self.notice = "Simulation and settings reset to their initial values."
            self.notice_is_error = False
            return
        else:
            return
        self.notice = message
        self.notice_is_error = False

    def _handle_click(self, position: tuple[int, int]) -> None:
        for key, rect in reversed(self.hitboxes):
            if rect.collidepoint(position):
                self.clicked_control = key
                self.click_feedback_until = pygame.time.get_ticks() + 220
                if key in ("weight", "battery", "wind_speed"):
                    self.active_slider = key
                    self._set_slider(key, position[0], rect)
                else:
                    if self.open_dropdown and not (
                        key in DROPDOWN_OPTIONS or key.startswith("option:")
                    ):
                        self.open_dropdown = None
                    self._activate(key)
                return

        if self.open_dropdown is not None:
            self.open_dropdown = None
        if self.selection_mode is not None:
            if self.map_view_rect.collidepoint(position):
                cell = screen_to_grid(
                    position, self.map_origin, self.tile_width, self.tile_height,
                    self.city.columns, self.city.rows, self.camera_rotation,
                )
                self._attempt_location(cell)
            else:
                self._attempt_location(None)
            return

    def _handle_mouse_motion(self, position: tuple[int, int]) -> None:
        if self.camera_dragging and self.last_camera_position is not None:
            delta_x = position[0] - self.last_camera_position[0]
            delta_y = position[1] - self.last_camera_position[1]
            self.camera_rotation = (self.camera_rotation + delta_x * 0.6) % 360
            self.camera_tilt = _clamp(
                self.camera_tilt - delta_y * 0.004, 0.2, 1.0
            )
            self.last_camera_position = position
            self.hovered_cell = None
            return
        if self.active_slider:
            for key, rect in self.hitboxes:
                if key == self.active_slider:
                    self._set_slider(key, position[0], rect)
                    return
        if self.map_view_rect.collidepoint(position):
            self.hovered_cell = screen_to_grid(
                position, self.map_origin, self.tile_width, self.tile_height,
                self.city.columns, self.city.rows, self.camera_rotation,
            )
        else:
            self.hovered_cell = None

    def _handle_wheel(self, delta: int, position: tuple[int, int]) -> None:
        if hasattr(self, "settings_viewport") and self.settings_viewport.collidepoint(position):
            self.settings_scroll = max(0, self.settings_scroll - delta * 32)
            max_scroll = max(0, self.settings_content_height - self.settings_viewport.height)
            self.settings_scroll = min(self.settings_scroll, max_scroll)
        else:
            self.page_scroll = max(0, self.page_scroll - delta * 42)

    def run(self) -> None:
        running = True
        while running:
            delta_seconds = self.clock.tick(60) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.VIDEORESIZE:
                    self.screen = pygame.display.set_mode(
                        (max(1, event.w), max(1, event.h)), pygame.RESIZABLE
                    )
                    self._draw()
                elif event.type == pygame.MOUSEWHEEL:
                    self._handle_wheel(event.y, pygame.mouse.get_pos())
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:
                        self._handle_click(event.pos)
                    elif (
                        event.button == 3
                        and self.map_view_rect.collidepoint(event.pos)
                        and self.selection_mode is None
                    ):
                        self.camera_dragging = True
                        self.last_camera_position = event.pos
                        self.open_dropdown = None
                    elif event.button in (4, 5):
                        self._handle_wheel(1 if event.button == 4 else -1, event.pos)
                elif event.type == pygame.MOUSEBUTTONUP:
                    if event.button == 1:
                        self.active_slider = None
                    elif event.button == 3:
                        self.camera_dragging = False
                        self.last_camera_position = None
                elif event.type == pygame.MOUSEMOTION:
                    self._handle_mouse_motion(event.pos)
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    if self.open_dropdown is not None:
                        self.open_dropdown = None
                    elif self.selection_mode is not None:
                        self.selection_mode = None
                        self.notice = "Location selection cancelled."
                        self.notice_is_error = False
            previous_message = self.simulator.message
            self.simulator.update(delta_seconds, self._mission_parameters())
            if self.simulator.message != previous_message:
                self.notice = self.simulator.message
                self.notice_is_error = self.simulator.status == "aborted"
            self._draw()
        pygame.quit()


def run() -> None:
    DronePlannerApp().run()
