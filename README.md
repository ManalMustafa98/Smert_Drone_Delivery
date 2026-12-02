# Smart Drone Delivery Planner

A resizable Pygame dashboard for planning and simulating one delivery across a
2D neighborhood grid. A* Search, Genetic Algorithm, and Simulated Annealing
can all plan routes and run in the simulator. Compare All flies a complete
delivery with each planner in sequence.

## Install and run

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

Run all tests with:

```powershell
python -m unittest discover -s tests -v
```

## Project structure

- `main.py` launches the application.
- `algorithms/astart.py` shows the standard A* `g`, `h`, and `f` scores, uses a
  Manhattan heuristic and parent map, and checks battery use.
- `algorithms/genetic.py` improves a small route population with selection,
  crossover, and mutation.
- `algorithms/annealing.py` tries nearby routes and gradually becomes less
  likely to accept a more costly route.
- `algorithms/routes.py` contains the shared randomized breadth-first route
  builder and route safety checks used by the two heuristic planners.
- `environment/grid.py` defines the 2D grid, buildings, restricted cells, and
  top-down projection helpers.
- `environment/constraints.py` centralizes route cost, travel time, energy,
  payload, battery-reserve, and weather rules shared by every planner.
- `environment/obstacles.py` defines repeatable moving bird and drone tracks
  and their one-cell safety buffers.
- `simulation/mission.py` flies the drone from its depot to pickup and then to
  drop-off, handling pauses, waits, replanning, and measured mission results.
- `gui/` contains the Pygame dashboard, mission configuration, and controls.
- `tests/` covers search behavior, individual constraints, combined missions,
  GUI controls, and rendering paths.

## Running a delivery

1. Select **A* Search**, **Genetic Algorithm**, or **Simulated Annealing** to
   use that planner for the simulated delivery. **Compare All** runs A*, GA,
   and SA one after another, returning the drone to its depot between runs.
   The header shows which algorithm is currently flying.
2. Set pickup and drop-off on valid cells on the map.
3. Configure package weight, battery, weather, wind, birds, and other drones.
4. Start the simulation. The drone departs from the map corner at grid cell
   `(0, 0)`, flies to pickup without the package, collects it, then flies to
   drop-off.
5. Pause, resume, or reset the simulation from the left settings panel. Reset Simulation
   keeps the selected settings and locations; Reset settings also clears them.

The genetic planner uses a population of 20 routes for 25 generations. The
annealing planner tries 250 route changes while cooling its acceptance rate.
Both use a fixed default random seed so the same settings produce repeatable
results.

The single-page dashboard keeps settings on the left, the large top-down
16-by-14 city grid in the center, and an algorithm comparison table on the
right. The table compares estimated distance, route cost, battery use, and
whether a route was found; during Compare All, it updates those values with
measured results after each flight. Dynamic conditions may change the route
during an animated flight. The grid fills its map viewport without a separate legend.
Hover over a cell to see its type and estimated step cost; cells on the active
route also show that route step's cost. Search, collision buffers, and movement
use grid coordinates. Buildings and no-fly zones are impassable. Birds and
other drones follow deterministic grid tracks. A one-cell Manhattan safety
buffer is kept around each enabled moving obstacle. When the next move becomes
unsafe or weather/wind settings change, the selected planner searches again;
the drone waits safely if blocked and aborts if no route becomes available
within two simulated minutes. Right-drag over the map to rotate the overhead
view; location selection continues to use the grid.

The settings panel uses compact paired controls so mission setup and the
simulation buttons fit without scrolling at a 768-pixel desktop height.

## Simplified planning assumptions

- Each cardinal grid move represents 100 metres. Diagonal moves are not used,
  so Manhattan distance is an admissible A* heuristic.
- A clear-weather cell takes 12 simulated seconds at the base speed. Light and
  moderate rain multiply route cost, travel time, and energy by 1.15 and 1.4.
- Wind direction means the direction the wind blows toward. Tailwinds reduce
  route cost and time; headwinds increase time and energy. Wind speed is
  capped at 60 km/h in the model.
- Route cost per cell is rain factor × wind factor × `(1 + 0.035 × package kg)`.
  Energy per cell starts at 0.75% and is adjusted for payload, rain, and
  headwind. The route must preserve a 15% battery reserve.
- Packages above 5 kg are rejected. Delivery time is measured by the
  simulation, but there is no delivery deadline.
- Heavy rain is a city-wide selected condition in this interface, so flight is
  held until it clears rather than inventing unconfigured local rain zones.
- Simulation time advances at 30 simulated seconds per real second. The route
  comparison table reports estimated planning metrics and does not compare
  execution or delivery time.

These are educational simulation formulas, not real aviation or safety
guidance. The project does not model 3D flight, physical forces, or real-world
collision avoidance.
