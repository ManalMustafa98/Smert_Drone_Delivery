"""User-editable mission configuration for the GUI."""

from __future__ import annotations

from dataclasses import dataclass

from environment.grid import Cell, CityGrid


@dataclass
class Configuration:
    algorithm: str = "Compare All"
    pickup: Cell | None = None
    dropoff: Cell | None = None
    package_weight: float = 2.0
    battery_capacity: int = 100
    weather: str = "Clear"
    wind_speed: int = 0
    wind_direction: str = "North"
    moving_birds: bool = False
    other_drones: bool = False

    def choose_location(
        self, location_type: str, cell: Cell | None, city: CityGrid
    ) -> tuple[bool, str]:
        if location_type not in ("pickup", "dropoff"):
            return False, "Unknown location type."
        error = city.location_error(cell)
        if error is not None:
            return False, error
        assert cell is not None
        other = self.dropoff if location_type == "pickup" else self.pickup
        if cell == other:
            return False, "Pickup and drop-off locations must be different."
        if location_type == "pickup":
            self.pickup = cell
            label = "Pickup"
        else:
            self.dropoff = cell
            label = "Drop-off"
        return True, f"{label} location set to grid {cell[0]}, {cell[1]}."

    def reset(self) -> None:
        defaults = Configuration()
        self.algorithm = defaults.algorithm
        self.pickup = defaults.pickup
        self.dropoff = defaults.dropoff
        self.package_weight = defaults.package_weight
        self.battery_capacity = defaults.battery_capacity
        self.weather = defaults.weather
        self.wind_speed = defaults.wind_speed
        self.wind_direction = defaults.wind_direction
        self.moving_birds = defaults.moving_birds
        self.other_drones = defaults.other_drones
