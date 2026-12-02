"""Pygame dashboard rendering and interaction for the GUI package."""

from __future__ import annotations

from math import sin

import pygame

from environment.constraints import movement_cost, validate_package_weight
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
from simulation.mission import MissionParameters, MissionSimulator, PlannerComparison
from .state import Configuration

BG = (20, 29, 44)
PANEL = (32, 47, 67)
PANEL_LIGHT = (46, 65, 88)
ACCENT = (93, 240, 217)
TEXT = (249, 251, 255)
MUTED = (192, 207, 225)
BORDER = (83, 112, 142)
BLUE = (96, 178, 255)
ROUTE_COLOR = (255, 126, 78)
ROUTE_OUTLINE = (255, 255, 255)
GREEN = (93, 230, 165)
AMBER = (255, 203, 112)
RED = (255, 119, 145)
PURPLE = (205, 170, 255)
CITY_BASE = (204, 218, 215)
CITY_ROAD = (98, 117, 135)
CITY_PARK = (124, 177, 132)
BUILDING_COLORS = {
    "home": (232, 177, 128),
    "house": (242, 201, 122),
    "office": (115, 166, 210),
    "warehouse": (169, 150, 214),
}
SLIDER_COLORS = {
    "weight": AMBER,
    "battery": GREEN,
    "wind_speed": BLUE,
}
BIRD_COLOR = (56, 76, 63)
BIRD_HIGHLIGHT = (213, 203, 169)
RAINFALL = {
    "Light Rain": (24, 115, 7),
    "Moderate Rain": (58, 175, 11),
    "Heavy Rain": (145, 255, 15),
}
ALGORITHMS = ("A* Search", "Genetic Algorithm", "Simulated Annealing", "Compare All")
COMPARE_ALGORITHMS = ("A* Search", "Genetic Algorithm", "Simulated Annealing")
ALGORITHM_COLORS = {
    "A* Search": BLUE,
    "Genetic Algorithm": PURPLE,
    "Simulated Annealing": AMBER,
    "Compare All": ACCENT,
}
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
        self.value_font = pygame.font.SysFont("segoeui", 13, bold=True)
        self.bold_font = pygame.font.SysFont("segoeui", 16, bold=True)
        self.heading_font = pygame.font.SysFont("bahnschrift", 20, bold=True)
        self.title_font = pygame.font.SysFont("bahnschrift", 25, bold=True)

        self.city = CityGrid()
        self.config = Configuration()
        self.obstacles = ObstacleField(self.city)
        self.simulator = MissionSimulator(self.city, self.obstacles)
        self.compare_all_running = False
        self.compare_all_index = 0
        self.compare_all_results: dict[str, PlannerComparison] = {}
        self.selection_mode: str | None = None
        self.open_dropdown: str | None = None
        self.clicked_control: str | None = None
        self.click_feedback_until = 0
        self.notice = "Select a pickup or drop-off button, then choose an open cell."
        self.notice_is_error = False
        self.hovered_cell: Cell | None = None
        self.settings_scroll = 0
        self.settings_content_height = 0
        self.hitboxes: list[tuple[str, pygame.Rect]] = []
        self.map_view_rect = pygame.Rect(0, 0, 0, 0)
        self.map_origin: Point = (0, 0)
        self.tile_width = 1.0
        self.tile_height = 1.0
        self.camera_rotation = 0.0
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
        self._text(
            self.screen, title, (rect.x + 17, rect.y + 13), TEXT,
            self.heading_font, rect.width - 34,
        )
        if subtitle:
            self._text(
                self.screen, subtitle, (rect.x + 18, rect.y + 39), MUTED, self.small_font,
                rect.width - 36,
            )

    def _layout(self) -> dict[str, pygame.Rect]:
        width, height = self.screen.get_size()
        margin = int(_clamp(width * 0.012, 8, 20))
        gap = int(_clamp(width * 0.01, 8, 14))
        content_width = max(1, width - margin * 2)
        side_width = int(_clamp(width * 0.19, 180, 260))
        compare_width = int(_clamp(width * 0.24, 220, 320))
        map_width = max(1, content_width - side_width - compare_width - gap * 2)
        top_y = 82
        row_height = max(1, height - top_y - 40)
        settings_rect = pygame.Rect(margin, top_y, side_width, row_height)
        map_rect = pygame.Rect(settings_rect.right + gap, top_y, map_width, row_height)
        compare_rect = pygame.Rect(map_rect.right + gap, top_y, compare_width, row_height)
        return {
            "settings": settings_rect,
            "map": map_rect,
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
            (44, 42), ACCENT, self.small_font,
        )
        indicator, color = self._algorithm_indicator()
        badge_width = self.small_font.size(indicator)[0] + 20
        badge = pygame.Rect(width - badge_width - 18, 19, badge_width, 32)
        pygame.draw.rect(self.screen, PANEL_LIGHT, badge, border_radius=6)
        pygame.draw.rect(self.screen, color, badge, width=1, border_radius=6)
        self._text(
            self.screen, indicator, (badge.x + 10, badge.y + 9), color,
            self.small_font, badge.width - 20,
        )

    def _algorithm_indicator(self) -> tuple[str, tuple[int, int, int]]:
        if self.compare_all_running:
            algorithm = COMPARE_ALGORITHMS[self.compare_all_index]
            run_state = {
                "paused": "PAUSED",
                "waiting": "WAITING",
            }.get(self.simulator.status, "RUN")
            return (
                f"{run_state} {self.compare_all_index + 1}/3 • {algorithm}",
                ALGORITHM_COLORS[algorithm],
            )
        if len(self.compare_all_results) == len(COMPARE_ALGORITHMS):
            return "COMPARE ALL COMPLETE", ACCENT
        if self.simulator.is_active:
            algorithm = self.simulator.params.algorithm
            if algorithm == "Compare All":
                algorithm = "A* Search"
            run_state = {
                "paused": "PAUSED",
                "waiting": "WAITING",
            }.get(self.simulator.status, "RUNNING")
            return f"{run_state} • {algorithm}", ALGORITHM_COLORS[algorithm]
        return (
            f"SELECTED • {self.config.algorithm}",
            ALGORITHM_COLORS[self.config.algorithm],
        )

    def _draw_settings(self, rect: pygame.Rect) -> None:
        pygame.draw.rect(self.screen, PANEL, rect, border_radius=5)
        pygame.draw.rect(self.screen, BORDER, rect, width=1, border_radius=5)
        viewport = pygame.Rect(rect.x + 8, rect.y + 14, rect.width - 16, rect.height - 28)
        self.hitboxes = []
        parent_clip = self.screen.get_clip()
        self.screen.set_clip(viewport.clip(parent_clip))
        y = viewport.y + 8 - self.settings_scroll
        x = viewport.x + 8
        width = viewport.width - 16
        vertical_gap = 10
        dropdown_menu: tuple[str, pygame.Rect, tuple[str, ...], str] | None = None
        mouse_position = pygame.mouse.get_pos()

        def section(label: str, color: tuple[int, int, int]) -> None:
            nonlocal y
            self._text(self.screen, label.upper(), (x, y + 2), color, self.small_font)
            pygame.draw.line(self.screen, BORDER, (x, y + 20), (x + width, y + 20))
            y += 24 + vertical_gap

        def dropdown(
            key: str, label: str, value: str,
            control_x: int | None = None, control_width: int | None = None,
            advance: bool = True,
        ) -> None:
            nonlocal y, dropdown_menu
            left = x if control_x is None else control_x
            button_width = width if control_width is None else control_width
            self._text(self.screen, label, (left, y), MUTED, self.small_font, button_width)
            button = pygame.Rect(left, y + 16, button_width, 27)
            highlighted = self._control_highlighted(key, button)
            open_menu = self.open_dropdown == key
            fill = (63, 101, 125) if highlighted or open_menu else (43, 64, 87)
            border = ACCENT if highlighted or open_menu else BORDER
            pygame.draw.rect(self.screen, fill, button, border_radius=5)
            pygame.draw.rect(self.screen, border, button, width=1, border_radius=5)
            value_font = self.small_font if button.width < 140 else self.font
            value_y = button.y + (button.height - value_font.get_height()) // 2
            self._text(
                self.screen, value, (button.x + 8, value_y), TEXT,
                value_font, button.width - 28,
            )
            pygame.draw.lines(
                self.screen, MUTED, False,
                ((button.right - 17, button.y + 10), (button.right - 13, button.y + 14),
                 (button.right - 9, button.y + 10)), 2,
            )
            self.hitboxes.append((key, button))
            if open_menu:
                dropdown_menu = (key, button, DROPDOWN_OPTIONS[key], value)
            if advance:
                y += 44

        def action_button(
            key: str, label: str, accent: tuple[int, int, int] = ACCENT,
            enabled: bool = True, control_x: int | None = None,
            control_width: int | None = None, button_height: int = 29,
            advance: bool = True,
        ) -> None:
            nonlocal y
            left = x if control_x is None else control_x
            button_width = width if control_width is None else control_width
            button = pygame.Rect(left, y, button_width, button_height)
            highlighted = enabled and self._control_highlighted(key, button)
            tint = 0.52 if highlighted else 0.32
            fill = (
                tuple(round(PANEL[i] * (1 - tint) + accent[i] * tint) for i in range(3))
                if enabled else (48, 61, 79)
            )
            text_color = TEXT if enabled else MUTED
            pygame.draw.rect(self.screen, fill, button, border_radius=5)
            pygame.draw.rect(
                self.screen, accent if enabled else BORDER, button,
                width=1, border_radius=5,
            )
            pygame.draw.line(
                self.screen, accent if enabled else BORDER,
                (button.x + 5, button.y + 5), (button.x + 5, button.bottom - 5), 2,
            )
            label_width = self.small_font.size(label)[0]
            self._text(
                self.screen, label,
                (button.centerx - label_width // 2, button.centery - self.small_font.get_height() // 2),
                text_color, self.small_font, button.width - 16,
            )
            if enabled:
                self.hitboxes.append((key, button))
            if advance:
                y += button_height + 4

        def slider(
            key: str, label: str, value_label: str, value: float,
            low: float, high: float, enabled: bool = True,
            control_x: int | None = None, control_width: int | None = None,
            advance: bool = True,
        ) -> int:
            nonlocal y
            left = x if control_x is None else control_x
            track_width = width if control_width is None else control_width
            slider_color = SLIDER_COLORS[key]
            label_width = self.small_font.size(label)[0]
            value_width = self.value_font.size(value_label)[0]
            one_line = label_width + value_width + 10 <= track_width - 4
            if one_line:
                self._text(
                    self.screen, label, (left, y), MUTED, self.small_font,
                    label_width,
                )
                self._text(
                    self.screen, value_label,
                    (left + track_width - value_width, y), slider_color,
                    self.value_font, value_width,
                )
                track_y = y + 20
                row_height = 34
            else:
                self._text(
                    self.screen, label, (left, y), MUTED, self.small_font,
                    track_width,
                )
                self._text(
                    self.screen, value_label, (left, y + 14), slider_color,
                    self.value_font, track_width,
                )
                track_y = y + 30
                row_height = 43
            track = pygame.Rect(left + 2, track_y, track_width - 4, 6)
            highlighted = enabled and self._control_highlighted(key, track.inflate(0, 18))
            pygame.draw.rect(
                self.screen, (55, 79, 104) if highlighted else (24, 36, 52),
                track, border_radius=3,
            )
            ratio = _clamp((value - low) / (high - low), 0, 1)
            filled = pygame.Rect(track.x, track.y, max(3, int(track.width * ratio)), track.height)
            pygame.draw.rect(self.screen, slider_color, filled, border_radius=3)
            knob_x = int(track.x + track.width * ratio)
            pygame.draw.circle(
                self.screen, TEXT, (knob_x, track.centery), 6,
            )
            pygame.draw.circle(
                self.screen, slider_color, (knob_x, track.centery), 6, 1,
            )
            if enabled:
                self.hitboxes.append((key, track.inflate(0, 18)))
            if advance:
                y += row_height
            return row_height

        def toggle(
            key: str, label: str, enabled: bool,
            control_x: int | None = None, control_width: int | None = None,
            advance: bool = True,
        ) -> None:
            nonlocal y
            left = x if control_x is None else control_x
            button_width = width if control_width is None else control_width
            button = pygame.Rect(left, y, button_width, 28)
            highlighted = self._control_highlighted(key, button)
            toggle_color = GREEN if enabled else ACCENT
            pygame.draw.rect(
                self.screen, (62, 93, 112) if highlighted else PANEL_LIGHT,
                button, border_radius=5,
            )
            pygame.draw.rect(
                self.screen, toggle_color if highlighted or enabled else BORDER,
                button, width=1, border_radius=5,
            )
            checkbox = pygame.Rect(button.x + 7, button.y + 7, 14, 14)
            pygame.draw.rect(self.screen, toggle_color if enabled else BG, checkbox, border_radius=3)
            if enabled:
                pygame.draw.lines(
                    self.screen, TEXT, False,
                    ((checkbox.x + 2, checkbox.y + 7), (checkbox.x + 5, checkbox.y + 10),
                     (checkbox.x + 11, checkbox.y + 3)), 2,
                )
            self._text(
                self.screen, label, (checkbox.right + 7, button.y + 7),
                TEXT, self.small_font, button.width - 34,
            )
            self.hitboxes.append((key, button))
            if advance:
                y += 32

        def compact_location(cell: Cell | None) -> str:
            return "Not set" if cell is None else f"Grid ({cell[0]}, {cell[1]})"

        section("Algorithm", BLUE)
        dropdown("algorithm", "Algorithm selection", self.config.algorithm)
        section("Mission", ACCENT)
        can_change_mission = not self.simulator.is_active
        column_gap = 8
        column_width = (width - column_gap) // 2
        second_column_x = x + column_width + column_gap
        action_button(
            "set_pickup", "Pickup", BLUE, can_change_mission,
            x, column_width, advance=False,
        )
        action_button(
            "set_dropoff", "Drop-off", AMBER, can_change_mission,
            second_column_x, column_width, advance=False,
        )
        y += 33 + vertical_gap
        self._text(
            self.screen, compact_location(self.config.pickup), (x + 3, y),
            MUTED, self.small_font, column_width - 6,
        )
        self._text(
            self.screen, compact_location(self.config.dropoff),
            (second_column_x + 3, y), MUTED, self.small_font, column_width - 6,
        )
        y += 18 + vertical_gap
        mission_slider_height = max(
            slider(
                "weight", "Package", f"{self.config.package_weight:.1f} kg",
                self.config.package_weight, 0.5, 8.0, can_change_mission,
                x, column_width, advance=False,
            ),
            slider(
                "battery", "Battery", f"{self.config.battery_capacity}%",
                self.config.battery_capacity, 20, 100, can_change_mission,
                second_column_x, column_width, advance=False,
            ),
        )
        y += mission_slider_height

        section("Weather", AMBER)
        dropdown("weather", "Conditions", self.config.weather)
        y += vertical_gap
        if column_width < 95:
            wind_slider_height = slider(
                "wind_speed", "Wind speed", f"{self.config.wind_speed} km/h",
                self.config.wind_speed, 0, 60, control_width=width, advance=False,
            )
            y += wind_slider_height
            dropdown("wind_direction", "Wind direction", self.config.wind_direction)
        else:
            wind_slider_height = slider(
                "wind_speed", "Wind speed", f"{self.config.wind_speed} km/h",
                self.config.wind_speed, 0, 60, control_x=x,
                control_width=column_width, advance=False,
            )
            dropdown(
                "wind_direction", "Direction", self.config.wind_direction,
                second_column_x, column_width, advance=False,
            )
            y += max(wind_slider_height, 44)

        section("Dynamic obstacles", PURPLE)
        toggle(
            "birds", "Birds", self.config.moving_birds,
            x, column_width, advance=False,
        )
        toggle(
            "other_drones", "Drones", self.config.other_drones,
            second_column_x, column_width, advance=False,
        )
        y += 32 + vertical_gap

        section("Simulation controls", GREEN)
        status = self.simulator.status
        action_button(
            "start", "Start mission", BLUE, status in ("idle", "aborted"),
            button_height=30,
        )
        action_button(
            "pause", "Pause", AMBER, status in ("running", "waiting"),
            x, column_width, advance=False,
        )
        action_button(
            "resume", "Resume", GREEN, status == "paused",
            second_column_x, column_width, advance=False,
        )
        y += 33 + vertical_gap
        action_button(
            "reset_sim", "Reset sim", PURPLE, status != "idle",
            x, column_width, advance=False,
        )
        action_button(
            "reset", "Defaults", RED,
            control_x=second_column_x, control_width=column_width,
            advance=False,
        )
        y += 33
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
            "Top-down city grid • right-drag to rotate",
        )
        right_label = f"{self.city.columns} × {self.city.rows} GRID"
        self._text(
            self.screen, right_label, (rect.right - 103, rect.y + 20), MUTED,
            self.small_font,
        )
        map_area = pygame.Rect(
            rect.x + 12, rect.y + 64, rect.width - 24, rect.height - 76,
        )
        self.map_view_rect = map_area
        pygame.draw.rect(self.screen, (27, 38, 45), map_area, border_radius=3)
        pygame.draw.rect(self.screen, BORDER, map_area, width=1, border_radius=3)

        available_width = max(1, map_area.width - 16)
        available_height = max(1, map_area.height - 16)
        cell_width_ratio = (
            available_width / self.city.columns
        ) / (
            available_height / self.city.rows
        )
        min_x, max_x, min_y, max_y = self._city_projection_bounds(cell_width_ratio)
        width_scale = available_width / max(1.0, max_x - min_x)
        height_scale = available_height / max(1.0, max_y - min_y)
        scale = min(width_scale, height_scale)
        self.tile_width = max(1.0, cell_width_ratio * scale)
        self.tile_height = max(1.0, scale)
        origin_x = map_area.centerx - (min_x + max_x) * scale / 2
        y_origin = map_area.centery - (min_y + max_y) * scale / 2
        self.map_origin = (origin_x, y_origin)

        for row in range(self.city.rows):
            for col in range(self.city.columns):
                cell = (col, row)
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
                pygame.draw.polygon(self.screen, (98, 116, 113), diamond, width=1)

        self._draw_restricted_zones()
        ordered_buildings = sorted(
            self.city.buildings,
            key=lambda building: building.col + building.row + building.width + building.depth,
        )
        for building in ordered_buildings:
            self._draw_building(building)
        self._draw_restricted_zone_labels()
        self._draw_trees()
        self._draw_weather()
        self._draw_birds()
        self._draw_other_drones()
        self._draw_route()
        self._draw_location_marker(self.simulator.start_cell, "DEPOT", ACCENT)
        self._draw_delivery_drone()
        self._draw_location_marker(self.config.pickup, "PICKUP", BLUE)
        self._draw_location_marker(self.config.dropoff, "DROP-OFF", AMBER)
        self._draw_hover()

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

    def _city_projection_bounds(
        self, cell_width_ratio: float = 1.0,
    ) -> tuple[float, float, float, float]:
        corners = (
            (-0.5, -0.5),
            (self.city.columns - 0.5, -0.5),
            (self.city.columns - 0.5, self.city.rows - 0.5),
            (-0.5, self.city.rows - 0.5),
        )
        points = [
            project_grid_vertex(
                col, row, (0.0, 0.0), cell_width_ratio, 1.0,
                self.camera_rotation,
            )
            for col, row in corners
        ]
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
        footprint = self._building_corners(building)
        base_color = BUILDING_COLORS.get(building.kind, building.color)
        pygame.draw.polygon(self.screen, base_color, footprint)
        pygame.draw.polygon(self.screen, (73, 91, 92), footprint, width=2)
        inset = [
            (
                point[0] + (sum(p[0] for p in footprint) / 4 - point[0]) * 0.12,
                point[1] + (sum(p[1] for p in footprint) / 4 - point[1]) * 0.12,
            )
            for point in footprint
        ]
        pygame.draw.polygon(self.screen, (205, 215, 210), inset, width=1)
        if building.kind == "warehouse":
            vent_center = tuple(round(sum(point[i] for point in footprint) / 4) for i in (0, 1))
            pygame.draw.rect(
                self.screen, (117, 132, 135),
                pygame.Rect(vent_center[0] - 5, vent_center[1] - 5, 10, 10),
            )
            pygame.draw.line(
                self.screen, (216, 223, 219),
                (vent_center[0] - 5, vent_center[1] - 5),
                (vent_center[0] + 5, vent_center[1] - 5), 1,
            )

    def _draw_trees(self) -> None:
        for cell in self.city.trees:
            center = self._project_position(cell)
            x, y = int(center[0]), int(center[1])
            radius = max(3, int(self.tile_width * 0.22))
            pygame.draw.circle(self.screen, (75, 120, 87), (x, y), radius)
            pygame.draw.circle(self.screen, (101, 146, 104), (x - 2, y - 2), max(2, radius - 2))

    def _draw_delivery_drone(self) -> None:
        center = self._project_position(self.simulator.position)
        self._draw_quadcopter(center, ACCENT, self.simulator.carries_parcel)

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
            self._project_position(cell)
            for cell in self.simulator.traveled_cells
        ]
        if len(traveled) > 1:
            draw_route_line(traveled, 4)
        if self.simulator.path:
            current = self._project_position(self.simulator.position)
            points = [current]
            points.extend(
                self._project_position(cell)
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
        scale = max(0.6, self.tile_width / 42) * size_factor
        x, y = map(int, ground_point)
        arm_x = max(5, round(self.tile_width * 0.24 * size_factor))
        arm_y = max(5, round(self.tile_height * 0.24 * size_factor))
        rotor_points = (
            (x - arm_x, y - arm_y), (x + arm_x, y - arm_y),
            (x - arm_x, y + arm_y), (x + arm_x, y + arm_y),
        )

        for rotor_x, rotor_y in rotor_points:
            pygame.draw.line(self.screen, (39, 54, 57), (x, y), (rotor_x, rotor_y), 3)
            pygame.draw.circle(
                self.screen, color, (rotor_x, rotor_y), max(3, round(3 * scale))
            )
            pygame.draw.circle(
                self.screen, (33, 49, 52), (rotor_x, rotor_y),
                max(4, round(5 * scale)), 1,
            )

        body_radius = max(4, round(5 * scale))
        body = ((x, y - body_radius), (x + body_radius, y),
                (x, y + body_radius), (x - body_radius, y))
        pygame.draw.polygon(self.screen, (42, 59, 62), body)
        pygame.draw.polygon(self.screen, color, body, width=2)
        pygame.draw.circle(self.screen, (222, 231, 227), (x, y), max(2, round(2 * scale)))

        if carries_parcel:
            parcel_size = max(5, round(8 * scale))
            pygame.draw.rect(
                self.screen, (218, 180, 124),
                pygame.Rect(x - parcel_size // 2, y + body_radius + 1, parcel_size, parcel_size),
            )
            pygame.draw.rect(
                self.screen, (91, 77, 60),
                pygame.Rect(x - parcel_size // 2, y + body_radius + 1, parcel_size, parcel_size),
                1,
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
            y = round(ground[1])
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
        cell = self.hovered_cell
        walkable = self.city.is_walkable(cell)
        color = ACCENT if walkable else RED
        pygame.draw.polygon(
            self.screen, color, self._cell_polygon(cell), width=3
        )
        lines = self._hover_details(cell, walkable)
        tooltip_width = min(
            max(190, max(self.small_font.size(line)[0] for line in lines) + 18),
            max(1, self.map_view_rect.width - 12),
        )
        tooltip_height = 12 + len(lines) * 19
        mouse_x, mouse_y = pygame.mouse.get_pos()
        tooltip_x = mouse_x + 14
        tooltip_y = mouse_y + 14
        if tooltip_x + tooltip_width > self.map_view_rect.right - 6:
            tooltip_x = mouse_x - tooltip_width - 14
        if tooltip_y + tooltip_height > self.map_view_rect.bottom - 6:
            tooltip_y = mouse_y - tooltip_height - 14
        tooltip_x = int(_clamp(
            tooltip_x, self.map_view_rect.left + 6,
            self.map_view_rect.right - tooltip_width - 6,
        ))
        tooltip_y = int(_clamp(
            tooltip_y, self.map_view_rect.top + 6,
            self.map_view_rect.bottom - tooltip_height - 6,
        ))
        tooltip = pygame.Rect(tooltip_x, tooltip_y, tooltip_width, tooltip_height)
        pygame.draw.rect(self.screen, (24, 33, 40), tooltip, border_radius=4)
        pygame.draw.rect(self.screen, color, tooltip, width=1, border_radius=4)
        for line_index, line in enumerate(lines):
            self._text(
                self.screen, line, (tooltip.x + 8, tooltip.y + 6 + line_index * 19),
                TEXT if line_index == 0 else MUTED, self.small_font,
                tooltip.width - 16,
            )

    def _hover_details(self, cell: Cell, walkable: bool) -> tuple[str, ...]:
        col, row = cell
        if self.city.is_building(cell):
            building = next(
                item for item in self.city.buildings if cell in item.cells()
            )
            description = f"{building.kind.title()} building"
        elif self.city.is_restricted(cell):
            description = "No-fly zone"
        elif self.city.is_road(cell):
            description = "Road"
        elif cell in self.city.trees:
            description = "Tree"
        elif cell in self.city.green_spaces:
            description = "Park"
        else:
            description = "Open cell"

        lines = [f"Cell ({col}, {row}) • {description}"]
        if not walkable:
            lines.extend(("Traversal: blocked", "Step cost: unavailable"))
            return tuple(lines)
        lines.append("Traversal: open")

        active_statuses = ("running", "paused", "waiting", "delivered")
        mission_active = self.simulator.status in active_statuses
        params = self.simulator.params if mission_active else self._mission_parameters()
        package_weight = (
            params.package_weight_kg
            if not mission_active or self.simulator.carries_parcel
            or self.simulator.status == "delivered"
            else 0.0
        )
        weight_error = validate_package_weight(package_weight, allow_empty=True)
        if params.weather == "Heavy Rain":
            lines.append("Step cost: unavailable in heavy rain")
            return tuple(lines)
        if weight_error is not None:
            lines.append("Step cost: unavailable for this package weight")
            return tuple(lines)

        neighbor_offsets = ((0, -1), (1, 0), (0, 1), (-1, 0))
        adjacent_costs = []
        for delta_col, delta_row in neighbor_offsets:
            neighbor = (col + delta_col, row + delta_row)
            if self.city.is_walkable(neighbor):
                adjacent_costs.append(
                    movement_cost(
                        cell, neighbor, params.weather, params.wind_speed_kmh,
                        params.wind_direction, package_weight,
                    ).route_cost
                )
        if adjacent_costs:
            average_cost = sum(adjacent_costs) / len(adjacent_costs)
            lines.append(f"Average adjacent step cost: {average_cost:.2f}")
        else:
            lines.append("Step cost: no open adjacent cells")

        if mission_active:
            for index, route_cell in enumerate(self.simulator.path):
                if route_cell != cell:
                    continue
                if index == 0:
                    lines.append("Active route: current cell")
                else:
                    route_step = movement_cost(
                        self.simulator.path[index - 1], cell,
                        params.weather, params.wind_speed_kmh,
                        params.wind_direction, package_weight,
                    )
                    lines.append(f"Active route step cost: {route_step.route_cost:.2f}")
                break
        return tuple(lines)

    def _draw_comparison(self, rect: pygame.Rect) -> None:
        narrow = rect.width < 270
        planner_names = ("A* Search", "Genetic Algorithm", "Simulated Annealing")
        compare_all_mode = (
            self.compare_all_running
            or bool(self.compare_all_results)
            or self.config.algorithm == "Compare All"
        )
        display_planners = (
            planner_names if compare_all_mode else (self.config.algorithm,)
        )
        if compare_all_mode and self.compare_all_running:
            subtitle = "Running algorithms one by one." if narrow else (
                "Each algorithm runs a full delivery in turn."
            )
        elif compare_all_mode and self.compare_all_results:
            subtitle = "Measured sequential results." if narrow else (
                "Measured results from sequential deliveries."
            )
        elif compare_all_mode:
            subtitle = "Run Compare All to compare routes."
        elif (
            self.simulator.status == "delivered"
            and self.simulator.params.algorithm == self.config.algorithm
        ):
            subtitle = "Measured delivery results."
        else:
            subtitle = "Results appear after delivery."
        self._panel(
            rect,
            "Comparison" if narrow else (
                "Algorithm comparison" if compare_all_mode else "Algorithm results"
            ),
            subtitle,
        )
        planner_values: dict[str, tuple[str, str, str, str]] = {}
        for planner_name in display_planners:
            comparison = None
            status = "—"
            if compare_all_mode:
                comparison = self.compare_all_results.get(planner_name)
                if self.compare_all_running:
                    status = (
                        "Running"
                        if planner_name == COMPARE_ALGORITHMS[self.compare_all_index]
                        else "Queued"
                    )
            elif self.simulator.params.algorithm == planner_name:
                if self.simulator.status == "delivered":
                    result = self.simulator.result
                    comparison = PlannerComparison(
                        result.distance_meters,
                        result.route_cost,
                        result.battery_consumed_percent,
                        result.delivery_time_minutes * 60.0,
                    )
                elif self.simulator.status == "aborted":
                    comparison = PlannerComparison(
                        None, None, None, None, self.simulator.message,
                    )
                elif self.simulator.status in ("running", "paused", "waiting"):
                    status = {
                        "running": "Running",
                        "paused": "Paused",
                        "waiting": "Waiting",
                    }[self.simulator.status]

            if comparison is None:
                planner_values[planner_name] = ("—", "—", "—", status)
            elif comparison.error is not None:
                planner_values[planner_name] = ("—", "—", "—", "Failed")
            else:
                planner_values[planner_name] = (
                    f"{comparison.distance_meters or 0.0:.0f} m",
                    f"{comparison.route_cost or 0.0:.2f}",
                    f"{comparison.battery_used_percent or 0.0:.1f}%",
                    "Done",
                )
        metric_names = ("Distance", "Route cost", "Battery used", "Status")
        x = rect.x + 14
        width = rect.width - 28
        y = rect.y + 70
        header_height = 44
        metric_fraction = 0.32 if compare_all_mode else 0.42
        planner_fraction = (1.0 - metric_fraction) / len(display_planners)
        column_widths = [int(width * metric_fraction)] + [
            int(width * planner_fraction) for _ in display_planners
        ]
        column_widths[-1] = width - sum(column_widths[:-1])
        short_names = {
            "A* Search": "A*",
            "Genetic Algorithm": "GA",
            "Simulated Annealing": "SA",
        }
        full_names = {
            "A* Search": ("A*", "Search"),
            "Genetic Algorithm": ("Genetic", "Algorithm"),
            "Simulated Annealing": ("Simulated", "Annealing"),
        }
        column_headers = (("Metric",),) + tuple(
            full_names[name] if width >= 280 else (short_names[name],)
            for name in display_planners
        )
        color_by_planner = {
            "A* Search": BLUE,
            "Genetic Algorithm": PURPLE,
            "Simulated Annealing": AMBER,
        }
        fill_by_planner = {
            "A* Search": (48, 83, 119),
            "Genetic Algorithm": (79, 64, 111),
            "Simulated Annealing": (122, 75, 77),
        }
        column_colors = (TEXT,) + tuple(
            color_by_planner[name] for name in display_planners
        )
        column_fills = ((53, 70, 92),) + tuple(
            fill_by_planner[name] for name in display_planners
        )
        pygame.draw.rect(
            self.screen, (61, 81, 104),
            pygame.Rect(x, y, width, header_height), border_radius=6,
        )
        column_x = x
        for column_index, (column_width, header_lines) in enumerate(
            zip(column_widths, column_headers)
        ):
            header_cell = pygame.Rect(
                column_x + 2, y + 2, column_width - 4, header_height - 4
            )
            pygame.draw.rect(
                self.screen, column_fills[column_index],
                header_cell, border_radius=4,
            )
            first_y = y + (7 if len(header_lines) > 1 else 15)
            for line_index, header in enumerate(header_lines):
                self._text(
                    self.screen, header,
                    (column_x + 5, first_y + line_index * 16),
                    column_colors[column_index],
                    self.small_font, column_width - 10,
                )
            column_x += column_width

        y += header_height
        comparison_rows = [
            (
                metric,
                *(
                    planner_values[name][metric_index]
                    for name in display_planners
                ),
            )
            for metric_index, metric in enumerate(metric_names)
        ]
        metric_colors = (BLUE, AMBER, GREEN, ACCENT)
        row_height = 38
        for row_index, row_values in enumerate(comparison_rows):
            row_rect = pygame.Rect(x, y, width, row_height)
            pygame.draw.rect(
                self.screen,
                (61, 81, 104) if row_index % 2 else (49, 68, 91),
                row_rect,
            )
            column_x = x
            for column_index, (column_width, value) in enumerate(
                zip(column_widths, row_values)
            ):
                if column_index == 0:
                    pygame.draw.rect(
                        self.screen, metric_colors[row_index],
                        pygame.Rect(column_x + 5, y + 13, 3, 12), border_radius=2,
                    )
                if value in ("Ready", "Done"):
                    value_color = GREEN
                elif value in ("No route", "Failed"):
                    value_color = RED
                elif value == "Running":
                    value_color = BLUE
                elif column_index > 0:
                    value_color = column_colors[column_index]
                else:
                    value_color = MUTED if value == "—" else TEXT
                self._text(
                    self.screen, value,
                    (column_x + (13 if column_index == 0 else 5), y + 11),
                    value_color, self.small_font,
                    column_width - (18 if column_index == 0 else 10),
                )
                column_x += column_width
            pygame.draw.line(
                self.screen, BORDER, (x, y + row_height - 1),
                (x + width, y + row_height - 1),
            )
            y += row_height

    def _draw_footer(self) -> None:
        width, height = self.screen.get_size()
        if self.notice:
            color = RED if self.notice_is_error else ACCENT
            messages = []
            if self.settings_content_height > self.settings_viewport.height:
                messages.append("Mouse wheel scrolls settings")
            messages.append(self.notice)
            if self.selection_mode or self.open_dropdown:
                messages.append("Esc cancels")
            label = "    •    ".join(messages)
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

    def _mission_parameters(self, algorithm: str | None = None) -> MissionParameters:
        return MissionParameters(
            package_weight_kg=self.config.package_weight,
            battery_capacity_percent=float(self.config.battery_capacity),
            weather=self.config.weather,
            wind_speed_kmh=self.config.wind_speed,
            wind_direction=self.config.wind_direction,
            birds_enabled=self.config.moving_birds,
            drones_enabled=self.config.other_drones,
            algorithm=algorithm or self.config.algorithm,
        )

    def _activate(self, key: str) -> None:
        if key.startswith("option:"):
            _, dropdown_key, value = key.split(":", 2)
            if self.simulator.is_active and dropdown_key == "algorithm":
                self.notice = "Algorithm selection is locked during delivery."
                self.notice_is_error = True
                return
            if dropdown_key == "algorithm":
                self._clear_compare_all()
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
            if self.config.algorithm == "Compare All":
                self._start_compare_all()
                return
            self._clear_compare_all()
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
            self._clear_compare_all()
            self.simulator.reset()
            self.notice = "Simulation reset; mission settings and locations were kept."
            self.notice_is_error = False
            return
        elif key == "reset":
            self._clear_compare_all()
            self.simulator.reset()
            self.config.reset()
            self.selection_mode = None
            self.settings_scroll = 0
            self.camera_rotation = 0.0
            self.notice = "Simulation and settings reset to their initial values."
            self.notice_is_error = False
            return
        else:
            return
        self.notice = message
        self.notice_is_error = False

    def _clear_compare_all(self) -> None:
        self.compare_all_running = False
        self.compare_all_index = 0
        self.compare_all_results = {}

    def _start_compare_all(self) -> None:
        self.compare_all_results = {}
        self.compare_all_index = 0
        self.compare_all_running = True
        self._start_next_compare_all()

    def _start_next_compare_all(self) -> None:
        while self.compare_all_index < len(COMPARE_ALGORITHMS):
            algorithm = COMPARE_ALGORITHMS[self.compare_all_index]
            started, message = self.simulator.start(
                self.config.pickup,
                self.config.dropoff,
                self._mission_parameters(algorithm),
            )
            if started:
                self.notice = (
                    f"Compare All {self.compare_all_index + 1}/3: "
                    f"running {algorithm}."
                )
                self.notice_is_error = False
                return

            self.compare_all_results[algorithm] = PlannerComparison(
                None, None, None, None, message,
            )
            self.compare_all_index += 1

        self._complete_compare_all()

    def _complete_compare_all(self) -> None:
        self.compare_all_running = False
        failures = [
            f"{name}: {result.error}"
            for name, result in self.compare_all_results.items()
            if result.error is not None
        ]
        if failures:
            self.notice = "Compare All finished with failures: " + "; ".join(failures)
            self.notice_is_error = True
        else:
            self.notice = "Compare All complete. All three deliveries succeeded."
            self.notice_is_error = False

    def _finish_compare_all_leg(self) -> None:
        if not self.compare_all_running:
            return
        if self.simulator.status not in ("delivered", "aborted"):
            return

        algorithm = COMPARE_ALGORITHMS[self.compare_all_index]
        if self.simulator.status == "delivered":
            result = self.simulator.result
            self.compare_all_results[algorithm] = PlannerComparison(
                result.distance_meters,
                result.route_cost,
                result.battery_consumed_percent,
                result.delivery_time_minutes * 60.0,
            )
        else:
            self.compare_all_results[algorithm] = PlannerComparison(
                None, None, None, None, self.simulator.message,
            )
        self.compare_all_index += 1
        self._start_next_compare_all()

    def _update_simulation(self, delta_seconds: float) -> None:
        previous_message = self.simulator.message
        self.simulator.update(delta_seconds, self._mission_parameters())
        if self.simulator.message != previous_message:
            self.notice = self.simulator.message
            self.notice_is_error = self.simulator.status == "aborted"
        self._finish_compare_all_leg()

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
            self.camera_rotation = (self.camera_rotation + delta_x * 0.6) % 360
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
            self._update_simulation(delta_seconds)
            self._draw()
        pygame.quit()


def run() -> None:
    DronePlannerApp().run()
