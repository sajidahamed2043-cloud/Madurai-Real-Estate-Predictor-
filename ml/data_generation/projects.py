"""Compatibility export of the unchanged model-snapshot project catalogue."""
from city_packs.loader import madurai_pack

MADURAI_INFRASTRUCTURE_PROJECTS = [p.model_dump() for p in madurai_pack().projects]
