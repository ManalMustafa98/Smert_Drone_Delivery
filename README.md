# Smart Drone Delivery Planner

A resizable Pygame dashboard for planning and simulating one delivery across a
2D neighborhood grid. A* Search is implemented; Genetic Algorithm and
Simulated Annealing remain unimplemented and are not selected automatically.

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
- `environment/grid.py` defines the 2D grid, buildings, restricted cells, and
  isometric projection helpers.
- `environment/constraints.py` centralizes route cost, travel time, energy,
  payload, battery-reserve, and weather rules for reuse by future planners.
- `environment/obstacles.py` defines repeatable moving bird and drone tracks
  and their one-cell safety buffers.
- `simulation/mission.py` flies the drone from its depot to pickup and then to
  drop-off, handling pauses, waits, replanning, and measured mission results.
- `gui/` contains the Pygame dashboard, mission configuration, and controls.
- `tests/` covers search behavior, individual constraints, combined missions,
  GUI controls, and rendering paths.

## Running a delivery

1. Select **A* Search** in Algorithm selection. The interface still lists the
   later algorithms, but Start will not run them.
2. Set pickup and drop-off on valid cells on the map.
3. Configure package weight, battery, weather, wind, birds, and other drones.
4. Start the simulation. The drone departs from the map corner at grid cell
   `(0, 0)`, flies to pickup without the package, collects it, then flies to
   drop-off.
5. Pause, resume, or reset the simulation from the sidebar. Reset Simulation
   keeps the selected settings and locations; Reset settings also clears them.

The map uses a 16-by-14 planning grid. Isometric projection is for display;
search, collision buffers, and movement use grid coordinates. Buildings and
no-fly zones are impassable. The dark outlined line shows the current A* route,
and the drone moves along its cell centers. Birds and other drones follow
deterministic grid tracks. A one-cell Manhattan safety buffer is kept around
each enabled moving obstacle. When the next move becomes unsafe or weather/wind
settings change, the planner searches again; the drone waits safely if blocked
and aborts if no route becomes available within two simulated minutes.
Right-drag over the map to rotate the view; drag up for a more top-down view and
down for a more side-on view. Location selection continues to use the grid.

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
- Packages above 5 kg are rejected. Delivery time is measured for comparison,
  but there is no delivery deadline.
- Heavy rain is a city-wide selected condition in this interface, so flight is
  held until it clears rather than inventing unconfigured local rain zones.
- Simulation time advances at 30 simulated seconds per real second. Execution
  time in the results table is measured A* computation time. Distance, cost,
  energy, delivery time, replans, collisions, and success come from the run;
  the GA and SA columns remain blank.

These are educational simulation formulas, not real aviation or safety
guidance. The project does not model 3D flight, physical forces, or real-world
collision avoidance.
