"""Single source of truth mapping notice/seed infrastructure vocabularies to What-If Simulator inputs.

Simulator accepted enums (from ``src/infrastructure/models.py``):
- ``ProjectType``: road, ring_road, it_park, metro_or_rail, bus_terminal,
  hospital, school, master_plan_change, other
- ``ProjectStatus`` (simulatable, non-cancelled): proposed, approved,
  under_construction, completed
"""

from __future__ import annotations

from typing import Optional

# Notice 6-stage vocabulary + seed 5-stage vocabulary -> simulator status (or None if not simulatable)
SIMULATOR_STATUS_MAP: dict[str, Optional[str]] = {
    # Notice / app 6-stage vocabulary
    "announced": "proposed",
    "tendered": "approved",
    "under_construction": "under_construction",
    "completed": "completed",
    "cancelled": None,
    "on_hold": None,
    # Seed / simulator vocabulary passthroughs
    "proposed": "proposed",
    "approved": "approved",
}

# Unambiguous notice & seed project types -> simulator ProjectType enum values.
SIMULATOR_TYPE_MAP: dict[str, str] = {
    # Notice types
    "metro": "metro_or_rail",
    "railway": "metro_or_rail",
    "ring_road": "ring_road",
    "highway": "road",
    "flyover": "road",
    "road_widening": "road",
    "it_park": "it_park",
    "bus_terminus": "bus_terminal",
    "hospital": "hospital",
    "education": "school",
    "other": "other",
    # Seed / simulator vocabulary passthroughs
    "metro_or_rail": "metro_or_rail",
    "road": "road",
    "bus_terminal": "bus_terminal",
    "school": "school",
    "master_plan_change": "master_plan_change",
}

# Notice ProjectType values that have no dedicated simulator category and are NOT guessed.
UNMAPPABLE_NOTICE_PROJECT_TYPES: tuple[str, ...] = (
    "airport",
    "industrial_corridor",
    "civic",
    "water_supply",
    "drainage",
)


def map_project_to_simulator(
    project_type: Optional[str],
    status: Optional[str],
) -> tuple[Optional[str], Optional[str]]:
    """Map ``(project_type, status)`` to ``(simulator_project_type, simulator_status)``.

    Returns ``None`` for statuses that cannot be simulated (``cancelled``, ``on_hold``,
    or unknown) and ``None`` for project types with no unambiguous simulator category
    (``airport``, ``industrial_corridor``, ``civic``, ``water_supply``, ``drainage``).
    """
    norm_type = (project_type or "").strip().lower()
    norm_status = (status or "").strip().lower()

    sim_type = SIMULATOR_TYPE_MAP.get(norm_type)
    sim_status = SIMULATOR_STATUS_MAP.get(norm_status)
    return sim_type, sim_status
