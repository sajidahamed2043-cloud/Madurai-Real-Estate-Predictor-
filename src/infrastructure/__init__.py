"""Module 3: Government infrastructure projects for Madurai Real Estate Predictor."""

from src.infrastructure.geo import compute_impact_weight, haversine_km
from src.infrastructure.loader import load_infrastructure_config, load_seed_projects
from src.infrastructure.models import (
    InfrastructureProject,
    ProjectLocalityLink,
    ProjectStatus,
    ProjectType,
)
from src.infrastructure.queries import get_projects_for_locality
from src.infrastructure.schemas import (
    InfrastructureProjectRead,
    InfrastructureProjectSeed,
    ProjectLocalityLinkRead,
)

__all__ = [
    "InfrastructureProject",
    "InfrastructureProjectRead",
    "InfrastructureProjectSeed",
    "ProjectLocalityLink",
    "ProjectLocalityLinkRead",
    "ProjectStatus",
    "ProjectType",
    "compute_impact_weight",
    "get_projects_for_locality",
    "haversine_km",
    "load_infrastructure_config",
    "load_seed_projects",
]
