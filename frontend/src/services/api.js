import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 8000,
  headers: {
    "Content-Type": "application/json",
  },
});

/**
 * Fetch backend and database health status from GET /api/health.
 */
export async function fetchHealthStatus() {
  const response = await apiClient.get("/api/health");
  return response.data;
}
