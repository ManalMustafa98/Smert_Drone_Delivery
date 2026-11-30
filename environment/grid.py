"""Grid and map-projection helpers for the city environment."""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, floor, radians, sin
from typing import TypeAlias

Cell: TypeAlias = tuple[int, int]
Point: TypeAlias = tuple[float, float]


@dataclass(frozen=True)
class Building:
    col: int
    row: int
    width: int
    depth: int
    height: int
    color: tuple[int, int, int]
    kind: str = "office"

    def cells(self) -> set[Cell]:
        return {
            (col, row)
            for col in range(self.col, self.col + self.width)
            for row in range(self.row, self.row + self.depth)
        }


@dataclass(frozen=True)
class RestrictedZone:
    col: int
    row: int
    width: int
    depth: int

    def cells(self) -> set[Cell]:
        return {
            (col, row)
            for col in range(self.col, self.col + self.width)
            for row in range(self.row, self.row + self.depth)
        }


class CityGrid:
    """A static neighborhood grid with open roads and selectable public cells."""

    def __init__(self) -> None:
        self.columns = 16
        self.rows = 14
        self.buildings = (
            Building(1, 0, 2, 2, 49, (166, 174, 169), "home"),
            Building(6, 0, 2, 2, 78, (160, 173, 179)),
            Building(12, 1, 3, 2, 37, (165, 169, 163), "warehouse"),
            Building(1, 5, 2, 2, 61, (158, 171, 173)),
            Building(6, 5, 2, 2, 54, (169, 177, 174)),
            Building(12, 5, 3, 3, 36, (158, 166, 160), "warehouse"),
            Building(1, 10, 2, 2, 46, (166, 174, 169), "home"),
            Building(6, 10, 2, 2, 67, (151, 165, 171)),
            Building(12, 10, 3, 2, 39, (165, 169, 163), "warehouse"),
            Building(0, 6, 1, 1, 28, (153, 167, 162), "house"),
            Building(4, 6, 1, 1, 27, (177, 174, 163), "house"),
            Building(8, 12, 1, 1, 28, (174, 175, 166), "house"),
            Building(15, 12, 1, 1, 31, (153, 167, 162), "house"),
        )
        self.restricted_zones = (RestrictedZone(8, 5, 2, 2),)
        self.trees: tuple[Cell, ...] = (
            (0, 0), (3, 0), (8, 3), (11, 3),
            (0, 7), (3, 6), (9, 8), (15, 8),
            (0, 11), (4, 11), (3, 3), (13, 3),
        )
        self.green_spaces = frozenset(
            self.trees
            + ((1, 3), (2, 6), (4, 8), (7, 3), (11, 8), (14, 8), (2, 11), (14, 12))
        )
        self.road_rows = frozenset((4, 9))
        self.road_columns = frozenset((5, 10))
        self._building_cells = set().union(*(building.cells() for building in self.buildings))
        self._restricted_cells = set().union(
            *(zone.cells() for zone in self.restricted_zones)
        )

    def in_bounds(self, cell: Cell) -> bool:
        col, row = cell
        return 0 <= col < self.columns and 0 <= row < self.rows

    def is_building(self, cell: Cell) -> bool:
        return cell in self._building_cells

    def is_restricted(self, cell: Cell) -> bool:
        return cell in self._restricted_cells

    def is_road(self, cell: Cell) -> bool:
        col, row = cell
        return row in self.road_rows or col in self.road_columns

    def is_walkable(self, cell: Cell) -> bool:
        return (
            self.in_bounds(cell)
            and cell not in self._building_cells
            and cell not in self._restricted_cells
        )

    def location_error(self, cell: Cell | None) -> str | None:
        if cell is None or not self.in_bounds(cell):
            return "Choose a location inside the city map."
        if self.is_building(cell):
            return "That cell is occupied by a building. Choose an open cell or road."
        if self.is_restricted(cell):
            return "That cell is inside a no-fly zone. Choose another location."
        return None


def project_grid_cell(
    cell: tuple[float, float],
    origin: Point,
    tile_width: float,
    tile_height: float,
    rotation_degrees: float = 0.0,
) -> Point:
    """Project the center of a grid cell onto the isometric screen plane."""
    col, row = cell
    return _project_grid_point(
        col, row, origin, tile_width, tile_height, rotation_degrees
    )


def project_grid_vertex(
    col: float,
    row: float,
    origin: Point,
    tile_width: float,
    tile_height: float,
    rotation_degrees: float = 0.0,
) -> Point:
    """Project a grid corner, where integer coordinates are cell boundaries."""
    return _project_grid_point(
        col, row, origin, tile_width, tile_height, rotation_degrees
    )


def _project_grid_point(
    col: float,
    row: float,
    origin: Point,
    tile_width: float,
    tile_height: float,
    rotation_degrees: float,
) -> Point:
    angle = radians(rotation_degrees)
    cosine = cos(angle)
    sine = sin(angle)
    screen_x = (col - row) * tile_width / 2
    screen_y = (col + row) * tile_height / 2
    return (
        origin[0] + screen_x * cosine - screen_y * sine,
        origin[1] + screen_x * sine + screen_y * cosine,
    )


def screen_to_grid(
    point: Point, origin: Point, tile_width: float, tile_height: float,
    columns: int, rows: int, rotation_degrees: float = 0.0,
) -> Cell | None:
    """Return the cell whose projected diamond contains point, or None."""
    if tile_width <= 0 or tile_height <= 0:
        return None

    screen_x = point[0] - origin[0]
    screen_y = point[1] - origin[1]
    angle = radians(rotation_degrees)
    unrotated_x = screen_x * cos(angle) + screen_y * sin(angle)
    unrotated_y = -screen_x * sin(angle) + screen_y * cos(angle)
    scaled_x = unrotated_x / (tile_width / 2)
    scaled_y = unrotated_y / (tile_height / 2)
    continuous_col = (scaled_x + scaled_y) / 2
    continuous_row = (scaled_y - scaled_x) / 2
    base_col = floor(continuous_col)
    base_row = floor(continuous_row)

    candidates: list[tuple[float, Cell]] = []
    for col in range(base_col - 1, base_col + 3):
        for row in range(base_row - 1, base_row + 3):
            if not (0 <= col < columns and 0 <= row < rows):
                continue
            center_x = col - row
            center_y = col + row
            distance = abs(scaled_x - center_x) + abs(scaled_y - center_y)
            if distance <= 1 + 1e-9:
                candidates.append((distance, (col, row)))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1][1], item[1][0]))
    return candidates[0][1]
