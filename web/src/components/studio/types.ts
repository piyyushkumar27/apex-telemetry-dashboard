/* Shared payload types for the studio cards. Mirrors the API responses exactly;
 * optional fields stay optional so a missing OpenF1 column renders as n/a. */

export type LapRow = {
  driver: string | null; driver_number: number | null; lap_number: number | null; position: number | null;
  lap_seconds: number | null; sector1_seconds: number | null; sector2_seconds: number | null; sector3_seconds: number | null;
  compound: string | null; tyre_life: number | null; gap_seconds: number | null; interval_seconds: number | null;
  best_gap_seconds: number | null; stint: number | null; pit_in: boolean | null; pit_out: boolean | null;
};

export type SectorBest = { lap_seconds: number | null; sector1_seconds: number | null; sector2_seconds: number | null; sector3_seconds: number | null };

export type LapsPayload = {
  laps: LapRow[];
  best_laps: Record<string, SectorBest>;
  session_best: SectorBest;
  gap_basis: string;
  drivers: { abbreviation: string; number?: string; team: string; color: string }[];
  session: { event: string | null; year: number | null; session_name: string | null; session_key: number | null; demo_mode: boolean };
  weather: {
    latest: { air_temperature_c: number | null; track_temperature_c: number | null; humidity_pct: number | null; wind_speed_ms: number | null; wind_direction_deg: number | null; rainfall: number | null } | null;
    samples: number;
  };
  track_status: { latest: string | null; history: { at: string | null; status: string }[] };
  race_control: { messages: { at: string | null; lap: number | null; category: string | null; flag: string | null; message: string | null }[] };
  corner_markers_available: boolean;
};

export type TracePoint = { driver: string; color: string; distance: number[]; speed: number[]; throttle: number[]; brake: number[]; lap_time: number; gap_to_fastest: number; top_speed?: number };
export type ComparisonPayload = {
  drivers: TracePoint[];
  delta: { distance: number[]; seconds: number[]; label: string };
  gap_convention?: string;
  corners?: { Number: number; Distance: number }[];
};

export type TrackTrace = { driver: string; color: string; x: number[]; y: number[]; distance: number[] };
export type SectorWinner = { Sector: number; Start: number; End: number; Winner: number };
export type TrackPayload = { traces: TrackTrace[]; sector_winners: SectorWinner[] };

export type Stint = { driver: string; stint: number | string | null; compound: string; start_lap: number | null; end_lap: number | null; laps: number | null };
export type TyresPayload = {
  stints: Stint[];
  laps: { driver: string; lap: number; compound: string; tyre_age: number; seconds: number }[];
  degradation: { driver: string; stint: number; compound: string; laps_used: number; slope_seconds_per_lap: number; r_squared: number }[];
  compound_colors?: Record<string, string>;
  fuel_correction_seconds_per_lap?: number;
};

export type StintKey = { driver: string; stint: string };

export type Schedule = { events: { meeting_key: number; meeting_name: string; location?: string }[] };
export type DriverRow = { abbreviation: string; team: string; team_color?: string; number?: string; position?: number | null };
export type SessionRow = { session_name: string };
