/**
 * 18 Madurai micro-market locality reference coordinates.
 *
 * Copied directly from: ml/data_generation/localities.py (MADURAI_LOCALITIES)
 * because GET /api/v1/localities returns only { locality_id, locality_name } without coordinates.
 *
 * NOTE: Approximate reference centroids (coords_verified=false) for synthetic demo display only.
 */

export const MADURAI_LOCALITIES = [
  { name: "Simmakkal", latitude: 9.926, longitude: 78.1215, zone_type: "core" },
  { name: "Goripalayam", latitude: 9.9315, longitude: 78.131, zone_type: "core" },
  { name: "Arapalayam", latitude: 9.9275, longitude: 78.1035, zone_type: "core" },
  { name: "Sellur", latitude: 9.9355, longitude: 78.117, zone_type: "core" },
  { name: "K.K. Nagar", latitude: 9.934, longitude: 78.146, zone_type: "developed" },
  { name: "Anna Nagar", latitude: 9.9225, longitude: 78.148, zone_type: "developed" },
  { name: "Tallakulam", latitude: 9.9365, longitude: 78.1345, zone_type: "developed" },
  { name: "S.S. Colony", latitude: 9.9295, longitude: 78.095, zone_type: "developed" },
  { name: "Mattuthavani", latitude: 9.946, longitude: 78.1585, zone_type: "developed" },
  { name: "Iyer Bungalow", latitude: 9.9635, longitude: 78.1365, zone_type: "developing" },
  { name: "Vandiyur", latitude: 9.918, longitude: 78.1635, zone_type: "developing" },
  { name: "Vilangudi", latitude: 9.951, longitude: 78.098, zone_type: "developing" },
  { name: "Villapuram", latitude: 9.898, longitude: 78.1235, zone_type: "developing" },
  { name: "Pasumalai", latitude: 9.899, longitude: 78.0885, zone_type: "developing" },
  { name: "Thirunagar", latitude: 9.886, longitude: 78.067, zone_type: "developing" },
  { name: "Avaniyapuram", latitude: 9.8805, longitude: 78.119, zone_type: "peripheral" },
  { name: "Thiruparankundram", latitude: 9.879, longitude: 78.0715, zone_type: "peripheral" },
  { name: "Othakadai", latitude: 9.957, longitude: 78.1875, zone_type: "peripheral" },
];
