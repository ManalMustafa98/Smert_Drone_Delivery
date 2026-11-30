"""Deterministic moving obstacle paths shared by planning and rendering."""

from __future__ import annotations

from dataclasses import dataclass

from .grid import Cell, CityGrid


@dataclass(frozen=True)
class MovingObstacle:
    kind: str
    cell: Cell
    color: tuple[int, int, int]
    position: tuple[float, float]


class ObstacleField:
    """Simple repeatable 2D tracks; occupancy is checked in grid cells."""

    def __init__(self, city: CityGrid) -> None:
        self.city = city
        self.bird_tracks = (
            tuple((col, 4) for col in range(16))
            + tuple((col, 4) for col in range(14, 0, -1)),
            tuple((col, 9) for col in range(15, -1, -1))
            + tuple((col, 9) for col in range(1, 15)),
            tuple((5, row) for row in range(14))
            + tuple((5, row) for row in range(12, 0, -1)),
        )
        self.drone_tracks = (
            tuple((5, row) for row in range(14))
            + tuple((5, row) for row in range(12, 0, -1)),
            tuple((10, row) for row in range(13, -1, -1))
            + tuple((10, row) for row in range(1, 13)),
        )

    @staticmethod
    def _track_position(
        track: tuple[Cell, ...], time_seconds: float, pace: float
    ) -> tuple[float, float]:
        progress = max(0.0, time_seconds) / pace
        index = int(progress) % len(track)
        fraction = progress - int(progress)
        start = track[index]
        end = track[(index + 1) % len(track)]
        return (
            start[0] + (end[0] - start[0]) * fraction,
            start[1] + (end[1] - start[1]) * fraction,
        )

    def obstacles_at(
        self,
        time_seconds: float,
        birds_enabled: bool,
        drones_enabled: bool,
    ) -> tuple[MovingObstacle, ...]:
        obstacles: list[MovingObstacle] = []
        if birds_enabled:
            for index, track in enumerate(self.bird_tracks):
                position = self._track_position(track, time_seconds + index * 13, 18)
                obstacles.append(MovingObstacle(
                    "bird", (round(position[0]), round(position[1])),
                    (56, 76, 63), position,
                ))
        if drones_enabled:
            for index, track in enumerate(self.drone_tracks):
                position = self._track_position(track, time_seconds + index * 19, 14)
                obstacles.append(MovingObstacle(
                    "drone", (round(position[0]), round(position[1])),
                    (206, 153, 78), position,
                ))
        return tuple(obstacles)

    def unsafe_cells_at(
        self,
        time_seconds: float,
        birds_enabled: bool,
        drones_enabled: bool,
        safety_radius: int = 1,
    ) -> set[Cell]:
        """Return occupied cells and their Manhattan safety buffer."""
        unsafe: set[Cell] = set()
        for obstacle in self.obstacles_at(time_seconds, birds_enabled, drones_enabled):
            col, row = obstacle.cell
            for dx in range(-safety_radius, safety_radius + 1):
                remaining = safety_radius - abs(dx)
                for dy in range(-remaining, remaining + 1):
                    cell = (col + dx, row + dy)
                    if self.city.in_bounds(cell):
                        unsafe.add(cell)
        return unsafe
