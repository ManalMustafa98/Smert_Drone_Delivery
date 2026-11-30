"""Shared movement costs and safety limits used by path planners."""

from __future__ import annotations

from dataclasses import dataclass

from .grid import Cell

CELL_DISTANCE_METERS = 100.0
BASE_CELL_SECONDS = 12.0
MAX_PACKAGE_WEIGHT_KG = 5.0
BATTERY_RESERVE_PERCENT = 15.0
WEATHER_OPTIONS = ("Clear", "Light Rain", "Moderate Rain", "Heavy Rain")

_WIND_VECTORS = {
    "North": (0.0, -1.0),
    "North-East": (0.7071, -0.7071),
    "East": (1.0, 0.0),
    "South-East": (0.7071, 0.7071),
    "South": (0.0, 1.0),
    "South-West": (-0.7071, 0.7071),
    "West": (-1.0, 0.0),
    "North-West": (-0.7071, -0.7071),
}
_WEATHER_COST = {"Clear": 1.0, "Light Rain": 1.15, "Moderate Rain": 1.4}
_WEATHER_TIME = {"Clear": 1.0, "Light Rain": 1.15, "Moderate Rain": 1.4}


@dataclass(frozen=True)
class MovementCost:
    route_cost: float
    distance_meters: float
    duration_seconds: float
    energy_percent: float


def validate_package_weight(weight_kg: float, allow_empty: bool = False) -> str | None:
    if weight_kg == 0 and allow_empty:
        return None
    if weight_kg <= 0:
        return "Package weight must be greater than zero."
    if weight_kg > MAX_PACKAGE_WEIGHT_KG:
        return f"Package is overweight; the drone limit is {MAX_PACKAGE_WEIGHT_KG:.1f} kg."
    return None


def movement_cost(
    start: Cell,
    end: Cell,
    weather: str,
    wind_speed_kmh: int,
    wind_direction: str,
    package_weight_kg: float,
) -> MovementCost:
    """Estimate cost, time, and energy for one cardinal grid-cell move."""
    if weather == "Heavy Rain":
        raise ValueError("Heavy rain prevents safe flight.")
    if weather not in _WEATHER_COST:
        raise ValueError(f"Unknown weather condition: {weather}.")
    if wind_direction not in _WIND_VECTORS:
        raise ValueError(f"Unknown wind direction: {wind_direction}.")
    weight_error = validate_package_weight(package_weight_kg, allow_empty=True)
    if weight_error:
        raise ValueError(weight_error)

    delta_col = end[0] - start[0]
    delta_row = end[1] - start[1]
    if abs(delta_col) + abs(delta_row) != 1:
        raise ValueError("A movement step must connect adjacent cardinal cells.")

    wind_x, wind_y = _WIND_VECTORS[wind_direction]
    movement_x, movement_y = float(delta_col), float(delta_row)
    wind_alignment = movement_x * wind_x + movement_y * wind_y
    wind_fraction = max(0.0, min(wind_speed_kmh, 60) / 60.0)
    wind_cost_factor = 1.0 - 0.25 * wind_fraction * wind_alignment
    load_factor = 1.0 + 0.035 * package_weight_kg
    weather_factor = _WEATHER_COST[weather]
    time_wind_factor = max(
        0.75, min(1.35, 1.0 - 0.2 * wind_fraction * wind_alignment)
    )
    headwind_factor = 1.0 + 0.2 * wind_fraction * max(0.0, -wind_alignment)

    return MovementCost(
        route_cost=weather_factor * wind_cost_factor * load_factor,
        distance_meters=CELL_DISTANCE_METERS,
        duration_seconds=(
            BASE_CELL_SECONDS * _WEATHER_TIME[weather] * time_wind_factor
        ),
        energy_percent=(
            0.75 * load_factor * weather_factor * headwind_factor
        ),
    )


def minimum_step_cost(
    weather: str, wind_speed_kmh: int, package_weight_kg: float
) -> float:
    """Return a lower bound per move for an admissible Manhattan heuristic."""
    if weather == "Heavy Rain":
        raise ValueError("Heavy rain prevents safe flight.")
    weather_factor = _WEATHER_COST.get(weather)
    if weather_factor is None:
        raise ValueError(f"Unknown weather condition: {weather}.")
    weight_error = validate_package_weight(package_weight_kg, allow_empty=True)
    if weight_error:
        raise ValueError(weight_error)
    wind_fraction = max(0.0, min(wind_speed_kmh, 60) / 60.0)
    return weather_factor * (1.0 - 0.25 * wind_fraction) * (
        1.0 + 0.035 * package_weight_kg
    )
