"""A straightforward A* search for safe grid routes."""

from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from math import inf

from environment.constraints import minimum_step_cost, movement_cost
from environment.grid import Cell, CityGrid


class NoSafeRouteError(ValueError):
    """Raised when no route satisfies the map and battery constraints."""


@dataclass(frozen=True)
class AStarRoute:
    path: tuple[Cell, ...]
    route_cost: float
    distance_meters: float
    duration_seconds: float
    energy_percent: float
    expanded_nodes: int


def astar_search(
    city: CityGrid,
    start: Cell,
    goal: Cell,
    *,
    weather: str = "Clear",
    wind_speed_kmh: int = 0,
    wind_direction: str = "North",
    package_weight_kg: float = 2.0,
    battery_budget_percent: float = inf,
    blocked_cells: set[Cell] | frozenset[Cell] = frozenset(),
) -> AStarRoute:
    """Find the lowest-cost cardinal route that fits the battery budget."""
    for label, cell in (("Start", start), ("Destination", goal)):
        error = city.location_error(cell)
        if error:
            raise NoSafeRouteError(f"{label}: {error}")

    if start == goal:
        return AStarRoute((start,), 0.0, 0.0, 0.0, 0.0, 0)
    if goal in blocked_cells:
        raise NoSafeRouteError(
            "The destination is temporarily within an obstacle's safety zone."
        )

    try:
        step_lower_bound = minimum_step_cost(
            weather, wind_speed_kmh, package_weight_kg
        )
    except ValueError as error:
        raise NoSafeRouteError(str(error)) from error

    # Manhattan distance is scaled by the minimum possible step cost.
    g = 0.0
    h = (abs(start[0] - goal[0]) + abs(start[1] - goal[1])) * step_lower_bound
    f = g + h
    open_list: list[tuple[float, Cell]] = [(f, start)]
    parent: dict[Cell, Cell] = {}
    g_score: dict[Cell, float] = {start: g}
    energy_used: dict[Cell, float] = {start: 0.0}
    distance: dict[Cell, float] = {start: 0.0}
    travel_time: dict[Cell, float] = {start: 0.0}
    closed_set: set[Cell] = set()
    expanded_nodes = 0
    battery_limited = False

    while open_list:
        _, current = heappop(open_list)
        if current in closed_set:
            continue

        if current == goal:
            path = [current]
            while current in parent:
                current = parent[current]
                path.append(current)
            path.reverse()
            return AStarRoute(
                tuple(path),
                g_score[goal],
                distance[goal],
                travel_time[goal],
                energy_used[goal],
                expanded_nodes,
            )

        closed_set.add(current)
        expanded_nodes += 1
        col, row = current
        neighbors = (
            (col + 1, row),
            (col - 1, row),
            (col, row + 1),
            (col, row - 1),
        )

        for neighbor in neighbors:
            if neighbor in closed_set or not city.is_walkable(neighbor):
                continue
            if neighbor in blocked_cells and neighbor != start:
                continue

            try:
                step = movement_cost(
                    current,
                    neighbor,
                    weather,
                    wind_speed_kmh,
                    wind_direction,
                    package_weight_kg,
                )
            except ValueError as error:
                raise NoSafeRouteError(str(error)) from error

            next_energy = energy_used[current] + step.energy_percent
            if next_energy > battery_budget_percent + 1e-9:
                battery_limited = True
                continue

            g = g_score[current] + step.route_cost
            if g >= g_score.get(neighbor, inf):
                continue

            parent[neighbor] = current
            g_score[neighbor] = g
            energy_used[neighbor] = next_energy
            distance[neighbor] = distance[current] + step.distance_meters
            travel_time[neighbor] = travel_time[current] + step.duration_seconds

            h = (
                abs(neighbor[0] - goal[0]) + abs(neighbor[1] - goal[1])
            ) * step_lower_bound
            f = g + h
            heappush(open_list, (f, neighbor))

    if battery_limited:
        reason = "No safe route fits the available battery while retaining the safety reserve."
    else:
        reason = "No safe route is available around buildings, no-fly zones, and obstacles."
    raise NoSafeRouteError(reason)
