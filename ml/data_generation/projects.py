"""Single source of truth for Madurai candidate infrastructure projects and stage history.

NOTICE: All records in this file are UNVERIFIED CANDIDATE BENCHMARK DATA (`is_verified=False`, `is_synthetic=True`, `provenance_status='assumed'`).
Coordinates, timelines, and impact parameters are approximate domain benchmarks for academic ML.
TODO: verify against official source (DTCP / NHAI / TN Registration Dept / TNRERA).
"""

from __future__ import annotations

import datetime
from typing import Any, Dict, List

# Single source of truth for candidate infrastructure projects.
# Normalization note: The legacy 'announced' status is normalized to 'proposed'
# representing the initial proposal/announcement stage before statutory approval.
MADURAI_INFRASTRUCTURE_PROJECTS: List[Dict[str, Any]] = [
    # -------------------------------------------------------------------------
    # COMPLETED PROJECTS (4 projects)
    # -------------------------------------------------------------------------
    {
        "name": "Kalaignar Centenary Library",
        "project_type": "civic",
        "status": "completed",
        "announced_date": datetime.date(2021, 6, 3),
        "approval_date": datetime.date(2021, 9, 15),
        "construction_start_date": datetime.date(2022, 1, 11),
        "expected_completion_date": datetime.date(2023, 6, 1),
        "completed_date": datetime.date(2023, 7, 15),
        "latitude": 9.9395,
        "longitude": 78.1360,
        "impact_radius_km": 2.5,
        "impact_strength": 0.65,  # ASSUMED
        "source_name": "TN Public Works Dept (PWD)",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2021, 6, 3), "provenance_status": "assumed", "notes": "Initial project announcement"},
            {"stage": "approved", "effective_from": datetime.date(2021, 9, 15), "provenance_status": "assumed", "notes": "Administrative sanction granted"},
            {"stage": "under_construction", "effective_from": datetime.date(2022, 1, 11), "provenance_status": "assumed", "notes": "Foundation work started"},
            {"stage": "completed", "effective_from": datetime.date(2023, 7, 15), "provenance_status": "assumed", "notes": "Inauguration and opening to public"},
        ],
    },
    {
        "name": "Madurai New Natham Elevated Highway (NH-785)",
        "project_type": "highway",
        "status": "completed",
        "announced_date": datetime.date(2018, 2, 15),
        "approval_date": datetime.date(2018, 11, 20),
        "construction_start_date": datetime.date(2019, 3, 1),
        "expected_completion_date": datetime.date(2022, 12, 31),
        "completed_date": datetime.date(2023, 4, 8),
        "latitude": 9.9671,  # Representative centroid of elevated corridor
        "longitude": 78.1374,
        "impact_radius_km": 3.5,
        "impact_strength": 0.85,  # ASSUMED
        "source_name": "NHAI Project Implementation Unit Madurai",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [
            {"seq": 1, "latitude": 9.9380, "longitude": 78.1350},
            {"seq": 2, "latitude": 9.9635, "longitude": 78.1365},
            {"seq": 3, "latitude": 9.9750, "longitude": 78.1380},
            {"seq": 4, "latitude": 9.9920, "longitude": 78.1400},
        ],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2018, 2, 15), "provenance_status": "assumed", "notes": "NHAI DPR proposal announced"},
            {"stage": "approved", "effective_from": datetime.date(2018, 11, 20), "provenance_status": "assumed", "notes": "MoRTH financial approval"},
            {"stage": "under_construction", "effective_from": datetime.date(2019, 3, 1), "provenance_status": "assumed", "notes": "Corridor civil works commence"},
            {"stage": "completed", "effective_from": datetime.date(2023, 4, 8), "provenance_status": "assumed", "notes": "Elevated corridor opened for traffic"},
        ],
    },
    {
        "name": "Periyar Bus Stand Modernization (Smart City)",
        "project_type": "bus_terminus",
        "status": "completed",
        "announced_date": datetime.date(2019, 1, 20),
        "approval_date": datetime.date(2019, 6, 15),
        "construction_start_date": datetime.date(2019, 10, 1),
        "expected_completion_date": datetime.date(2021, 8, 1),
        "completed_date": datetime.date(2021, 12, 8),
        "latitude": 9.9160,
        "longitude": 78.1115,
        "impact_radius_km": 2.2,
        "impact_strength": 0.70,  # ASSUMED
        "source_name": "Madurai Smart City Corporation",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2019, 1, 20), "provenance_status": "assumed", "notes": "Smart city proposal"},
            {"stage": "approved", "effective_from": datetime.date(2019, 6, 15), "provenance_status": "assumed", "notes": "Tender awarded"},
            {"stage": "under_construction", "effective_from": datetime.date(2019, 10, 1), "provenance_status": "assumed", "notes": "Demolition and civil construction"},
            {"stage": "completed", "effective_from": datetime.date(2021, 12, 8), "provenance_status": "assumed", "notes": "Terminal opened to public"},
        ],
    },
    {
        "name": "ELCOT IT Park Ilandaikulam",
        "project_type": "it_park",
        "status": "completed",
        "announced_date": datetime.date(2019, 4, 10),
        "approval_date": datetime.date(2019, 10, 15),
        "construction_start_date": datetime.date(2020, 2, 1),
        "expected_completion_date": datetime.date(2022, 3, 31),
        "completed_date": datetime.date(2022, 9, 15),
        "latitude": 9.9530,
        "longitude": 78.1630,
        "impact_radius_km": 3.0,
        "impact_strength": 0.80,  # ASSUMED
        "source_name": "Electronics Corporation of Tamil Nadu (ELCOT)",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2019, 4, 10), "provenance_status": "assumed", "notes": "ELCOT expansion proposal"},
            {"stage": "approved", "effective_from": datetime.date(2019, 10, 15), "provenance_status": "assumed", "notes": "Board sanction"},
            {"stage": "under_construction", "effective_from": datetime.date(2020, 2, 1), "provenance_status": "assumed", "notes": "Building work started"},
            {"stage": "completed", "effective_from": datetime.date(2022, 9, 15), "provenance_status": "assumed", "notes": "SEZ facility completed"},
        ],
    },
    # -------------------------------------------------------------------------
    # UNDER CONSTRUCTION / APPROVED PROJECTS (5 projects)
    # -------------------------------------------------------------------------
    {
        "name": "AIIMS Madurai at Thoppur",
        "project_type": "hospital",
        "status": "under_construction",
        "announced_date": datetime.date(2015, 2, 28),
        "approval_date": datetime.date(2018, 12, 17),
        "construction_start_date": datetime.date(2024, 3, 5),
        "expected_completion_date": datetime.date(2026, 10, 31),
        "completed_date": None,
        "latitude": 9.8450,
        "longitude": 78.0450,
        "impact_radius_km": 6.0,
        "impact_strength": 0.90,  # ASSUMED
        "source_name": "Ministry of Health & Family Welfare / AIIMS",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2015, 2, 28), "provenance_status": "assumed", "notes": "Union budget announcement"},
            {"stage": "approved", "effective_from": datetime.date(2018, 12, 17), "provenance_status": "assumed", "notes": "Cabinet approval and site selection"},
            {"stage": "under_construction", "effective_from": datetime.date(2024, 3, 5), "provenance_status": "assumed", "notes": "Main hospital civil works commenced"},
        ],
    },
    {
        "name": "Madurai Airport Terminal Expansion & Runway Extension",
        "project_type": "airport",
        "status": "under_construction",
        "announced_date": datetime.date(2019, 8, 15),
        "approval_date": datetime.date(2021, 7, 20),
        "construction_start_date": datetime.date(2023, 9, 10),
        "expected_completion_date": datetime.date(2026, 12, 31),
        "completed_date": None,
        "latitude": 9.8345,
        "longitude": 78.0934,
        "impact_radius_km": 5.5,
        "impact_strength": 0.85,  # ASSUMED
        "source_name": "Airports Authority of India (AAI)",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2019, 8, 15), "provenance_status": "assumed", "notes": "Masterplan expansion announcement"},
            {"stage": "approved", "effective_from": datetime.date(2021, 7, 20), "provenance_status": "assumed", "notes": "Land acquisition and MoCA sanction"},
            {"stage": "under_construction", "effective_from": datetime.date(2023, 9, 10), "provenance_status": "assumed", "notes": "Runway extension and terminal work"},
        ],
    },
    {
        "name": "Goripalayam Junction Flyover (candidate)",
        "project_type": "civic",
        "status": "under_construction",
        "announced_date": datetime.date(2021, 11, 20),
        "approval_date": datetime.date(2022, 7, 15),
        "construction_start_date": datetime.date(2023, 1, 25),
        "expected_completion_date": datetime.date(2025, 12, 31),
        "completed_date": None,
        "latitude": 9.9315,
        "longitude": 78.1310,
        "impact_radius_km": 2.2,
        "impact_strength": 0.75,  # ASSUMED
        "source_name": "State Highways Department (Projects Division)",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2021, 11, 20), "provenance_status": "assumed", "notes": "Junction decongestion scheme announced"},
            {"stage": "approved", "effective_from": datetime.date(2022, 7, 15), "provenance_status": "assumed", "notes": "Administrative sanction"},
            {"stage": "under_construction", "effective_from": datetime.date(2023, 1, 25), "provenance_status": "assumed", "notes": "Pier construction on AV Bridge side"},
        ],
    },
    {
        "name": "ELCOT IT Park Vadapalanji Phase 2 (candidate)",
        "project_type": "it_park",
        "status": "under_construction",
        "announced_date": datetime.date(2020, 9, 10),
        "approval_date": datetime.date(2021, 12, 5),
        "construction_start_date": datetime.date(2022, 11, 15),
        "expected_completion_date": datetime.date(2025, 6, 30),
        "completed_date": None,
        "latitude": 9.9320,
        "longitude": 78.0160,
        "impact_radius_km": 4.0,
        "impact_strength": 0.80,  # ASSUMED
        "source_name": "ELCOT",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2020, 9, 10), "provenance_status": "assumed", "notes": "Phase 2 expansion proposal"},
            {"stage": "approved", "effective_from": datetime.date(2021, 12, 5), "provenance_status": "assumed", "notes": "State government financial clearance"},
            {"stage": "under_construction", "effective_from": datetime.date(2022, 11, 15), "provenance_status": "assumed", "notes": "Infrastructure construction commences"},
        ],
    },
    {
        "name": "Madurai-Thoothukudi Industrial Corridor - Kappalur Cluster (candidate)",
        "project_type": "industrial_corridor",
        "status": "approved",
        "announced_date": datetime.date(2020, 2, 14),
        "approval_date": datetime.date(2022, 5, 18),
        "construction_start_date": None,
        "expected_completion_date": datetime.date(2027, 3, 31),
        "completed_date": None,
        "latitude": 9.8310,
        "longitude": 78.0320,
        "impact_radius_km": 5.0,
        "impact_strength": 0.75,  # ASSUMED
        "source_name": "TIDCO / SIPCOT",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2020, 2, 14), "provenance_status": "assumed", "notes": "Industrial corridor plan announced"},
            {"stage": "approved", "effective_from": datetime.date(2022, 5, 18), "provenance_status": "assumed", "notes": "SIPCOT cluster land sanction"},
        ],
    },
    # -------------------------------------------------------------------------
    # PROPOSED / ANNOUNCED PROJECTS (3 projects)
    # -------------------------------------------------------------------------
    # NOTE: This training-dataset snapshot treats Madurai Metro Phase 1 as "approved",
    # whereas data/seed/infrastructure_projects.json lists it as "proposed" and news
    # reports from July 2026 state that the Union ministry returned the DPR a second time.
    # Kept unchanged here so inference features stay aligned with the trained model.
    {
        "name": "Madurai Metro Rail Corridor Phase 1",
        "project_type": "metro",
        "status": "approved",
        "announced_date": datetime.date(2021, 5, 10),
        "approval_date": datetime.date(2023, 7, 15),
        "construction_start_date": None,
        "expected_completion_date": datetime.date(2028, 12, 31),
        "completed_date": None,
        "latitude": 9.9088,  # Representative centroid of 31 km route
        "longitude": 78.1088,
        "impact_radius_km": 3.0,
        "impact_strength": 0.95,  # ASSUMED
        "source_name": "Chennai Metro Rail Limited (CMRL) DPR",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [
            {"seq": 1, "latitude": 9.8250, "longitude": 78.0050},  # Thirumangalam
            {"seq": 2, "latitude": 9.8860, "longitude": 78.0670},  # Thirunagar
            {"seq": 3, "latitude": 9.8790, "longitude": 78.0715},  # Thiruparankundram
            {"seq": 4, "latitude": 9.9155, "longitude": 78.1105},  # Madurai Junction / Periyar
            {"seq": 5, "latitude": 9.9290, "longitude": 78.1260},  # Simmakkal / Goripalayam
            {"seq": 6, "latitude": 9.9340, "longitude": 78.1460},  # K.K. Nagar
            {"seq": 7, "latitude": 9.9450, "longitude": 78.1575},  # Mattuthavani Bus Terminus
            {"seq": 8, "latitude": 9.9570, "longitude": 78.1875},  # Othakadai High Court Bench
        ],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2021, 5, 10), "provenance_status": "assumed", "notes": "Feasibility study announced"},
            {"stage": "approved", "effective_from": datetime.date(2023, 7, 15), "provenance_status": "assumed", "notes": "State government approved Detailed Project Report"},
        ],
    },
    {
        "name": "Madurai Outer Ring Road Northern Arc (candidate)",
        "project_type": "ring_road",
        "status": "proposed",
        "announced_date": datetime.date(2022, 8, 20),
        "approval_date": None,
        "construction_start_date": None,
        "expected_completion_date": datetime.date(2028, 6, 30),
        "completed_date": None,
        "latitude": 9.9647,  # Representative centroid of northern arc
        "longitude": 78.1392,
        "impact_radius_km": 3.5,
        "impact_strength": 0.85,  # ASSUMED
        "source_name": "Highways & Minor Ports Dept / NHAI",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [
            {"seq": 1, "latitude": 9.9980, "longitude": 78.0600},  # Samayanallur
            {"seq": 2, "latitude": 9.9950, "longitude": 78.0980},  # Alanganallur Rd
            {"seq": 3, "latitude": 9.9880, "longitude": 78.1420},  # New Natham Rd
            {"seq": 4, "latitude": 9.9720, "longitude": 78.1750},  # Kadachanendal
            {"seq": 5, "latitude": 9.9800, "longitude": 78.2100},  # Chittampatti Junction
            {"seq": 6, "latitude": 9.8550, "longitude": 78.1500},  # Valayankulam
        ],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2022, 8, 20), "provenance_status": "assumed", "notes": "Northern alignment conceptual proposal"},
        ],
    },
    {
        "name": "Mattuthavani Integrated Bus Terminal & Logistics Modernization (candidate)",
        "project_type": "bus_terminus",
        "status": "proposed",
        "announced_date": datetime.date(2023, 3, 12),
        "approval_date": None,
        "construction_start_date": None,
        "expected_completion_date": datetime.date(2027, 12, 31),
        "completed_date": None,
        "latitude": 9.9455,
        "longitude": 78.1570,
        "impact_radius_km": 2.5,
        "impact_strength": 0.70,  # ASSUMED
        "source_name": "Madurai Municipal Corporation / DTCP",
        "source_url": None,
        "is_verified": False,
        "is_synthetic": True,
        "provenance_status": "assumed",
        "route_points": [],
        "stage_history": [
            {"stage": "proposed", "effective_from": datetime.date(2023, 3, 12), "provenance_status": "assumed", "notes": "Logistics hub modernization proposed"},
        ],
    },
]
