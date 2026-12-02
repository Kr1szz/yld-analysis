"""Central configuration: paths, study area, seasons, thresholds and seeds."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
BOUNDARY_DIR = DATA / "boundaries"
BOUNDARY_SOURCE_DIR = BOUNDARY_DIR / "source"
OUT = ROOT.parent / "outputs" / "sentinel2"  # repository-level outputs/ folder
SOURCE_PDF = RAW / "Sringeri_3Y_Dataset.pdf"
POINTS_CSV = RAW / "sringeri_points.csv"

# --- Study areas (AOIs) -------------------------------------------------------
# Per-AOI names and folders are bound by set_aoi(); modules read them at call time.
STATE_NAME = "Karnataka"
AOIS = {
    "sringeri": {"taluk": "Sringeri", "taluk_aliases": ("sringeri", "shringeri"),
                 "district": "Chikkamagaluru",
                 "district_aliases": ("chikmagalur", "chikkamagaluru", "chikkamagalur", "chickmagalur"),
                 "has_points": True},
    "sulya": {"taluk": "Sulya", "taluk_aliases": ("sulya", "sullia", "sulia"),
              "district": "Dakshina Kannada", "district_aliases": ("dakshinakannada", "dakshin kannad"),
              "has_points": False},
}
AOI = "sringeri"
TALUK_NAME = DISTRICT_NAME = ""
TALUK_ALIASES = DISTRICT_ALIASES = ()
HAS_POINTS = True
IMAGERY = TABLES = FIGURES = MAPS = MODELS = LABELLING = OUT
BOUNDARIES_GPKG = BOUNDARY_DIR / "admin_boundaries.gpkg"


def set_aoi(name: str) -> None:
    """Bind the per-AOI names and output folders (data/imagery/<aoi>, ../outputs/sentinel2/<aoi>/...)."""
    global AOI, TALUK_NAME, TALUK_ALIASES, DISTRICT_NAME, DISTRICT_ALIASES, HAS_POINTS
    global IMAGERY, TABLES, FIGURES, MAPS, MODELS, LABELLING, BOUNDARIES_GPKG
    if name not in AOIS:
        raise ValueError(f"Unknown AOI {name!r}; choose from {sorted(AOIS)}")
    a = AOIS[name]
    AOI = name
    TALUK_NAME, TALUK_ALIASES = a["taluk"], a["taluk_aliases"]
    DISTRICT_NAME, DISTRICT_ALIASES = a["district"], a["district_aliases"]
    HAS_POINTS = a["has_points"]
    IMAGERY = DATA / "imagery" / name
    base = OUT / name
    TABLES, FIGURES, MAPS, MODELS, LABELLING = (base / "tables", base / "figures", base / "maps",
                                                base / "models", base / "labelling")
    BOUNDARIES_GPKG = BOUNDARY_DIR / f"admin_boundaries_{name}.gpkg"


set_aoi(AOI)

WGS84 = "EPSG:4326"
UTM = "EPSG:32643"  # WGS 84 / UTM zone 43N (metres)

# geoBoundaries (gbOpen) India release pinned to commit 9469f09; LFS media host
# avoids the 504s that the github.com/raw redirect produces for large files.
GEOBOUNDARIES_BASE = (
    "https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/"
    "9469f09592ced973a3448cf66b6100b741b64c0d/releaseData/gbOpen/IND"
)

# --- Sentinel-2 ---------------------------------------------------------------
STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
S2_COLLECTION = "sentinel-2-l2a"
S2_BANDS = ["B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12"]
S2_MAX_CLOUD = 30
S2_RESOLUTION = 10
SCL_MASK_CLASSES = (0, 1, 3, 8, 9, 10)  # no-data, saturated, shadow, cloud med/high, cirrus
BOA_OFFSET = 1000  # processing baseline >= 04.00 (from 2022-01-25)
QUANTIFICATION = 10000.0
YEARS = (2023, 2024, 2025)
DRY_MONTHS = (1, 2, 3, 4)  # Jan-Apr, clear-sky season used for composites
POST_MONSOON_MONTHS = (10, 11, 12)  # Oct-Dec, second clear-ish season (plantation phenology)
PLANTATION_YEAR = 2025  # dry season of this year + post-monsoon of the year before

COMPOSITE_BUFFER_M = 1000

# --- Point dataset ------------------------------------------------------------
POINT_BANDS = ["B2", "B3", "B4", "B5", "B8", "B11"]
WEATHER_COLS = ["Dewpoint_Mean_C", "Precip_Total_mm", "Relative_Humidity_Pct", "Temp_Mean_C"]
PDF_INDEX_COLS = ["NDMI", "NDRE", "NDVI"]
EXPECTED_ROWS = 2624
EXPECTED_POINTS = 100
COORD_DECIMALS = 6

# Dry (non-monsoon) months used for label baselines: Jan-May + Oct-Dec.
LABEL_SEASON_MONTHS = (1, 2, 3, 4, 5, 10, 11, 12)
BASELINE_YEAR, MID_YEAR, FINAL_YEAR = 2023, 2024, 2025

# --- Labels -------------------------------------------------------------------
CANOPY_NDVI_MIN = 0.45  # from the Colab notebook's arecanut canopy mask
Z_STRESSED = -0.5
Z_SUSPECTED = -1.5
NDMI_DROUGHT_DROP = -0.05  # NDMI drop larger than this => drought explanation, not YLD
CLASS_ORDER = ["Healthy", "Stressed", "Suspected YLD"]
# Status palette (good / warning / critical) + muted gray; classes also get distinct markers.
CLASS_COLORS = {"Healthy": "#0ca30c", "Stressed": "#fab219", "Suspected YLD": "#d03b3b",
                "Non-canopy": "#898781"}
CLASS_MARKERS = {"Healthy": "o", "Stressed": "^", "Suspected YLD": "X", "Non-canopy": "s"}
PROXY_NOTE = "Suspected YLD = proxy label from adjusted NDRE decline, not field-verified"

# --- Modelling ----------------------------------------------------------------
SEED = 42
CORR_THRESHOLD = 0.90
N_SPATIAL_GROUPS = 5
CV_REPEATS = 5
BLOCKS_PER_FOLD = 3  # spatial blocks per outer fold; repeats re-allocate whole blocks to folds
TARGET_OA = 0.85
TARGET_KAPPA = 0.80
NEXT_MONTH_MAX_GAP = 2


# --- Ancillary layers (Planetary Computer) ------------------------------------
DEM_COLLECTION = "cop-dem-glo-30"
WORLDCOVER_COLLECTION = "esa-worldcover"
S1_COLLECTION = "sentinel-1-rtc"
WORLDCOVER = {"tree": 10, "shrub": 20, "grass": 30, "crop": 40, "built": 50, "bare": 60, "water": 80,
              "wetland": 90, "mangrove": 95}

# --- Plantation (arecanut) mapping --------------------------------------------
LC_CLASSES = ["Arecanut", "Forest & other tree crops", "Other vegetation", "Non-vegetation"]
LC_COLORS = {"Arecanut": "#8c2d04", "Forest & other tree crops": "#1c5cab",
             "Other vegetation": "#eda100", "Non-vegetation": "#898781"}
RULES = {
    "areca_relelev_max_m": 15.0,     # valley bottom: <= 15 m above the local (500 m) minimum
    "areca_slope_max_deg": 10.0,
    "areca_ndvi_min": 0.60,          # both seasons (irrigated, evergreen canopy)
    "areca_near_settle_m": 1000.0,   # within 1 km of built-up / cropland
    "forest_slope_min_deg": 20.0,
    "forest_relelev_min_m": 60.0,
    "forest_far_settle_m": 500.0,
    "other_ndvi_dry_max": 0.50,
    "other_seasonal_amp_min": 0.15,  # |NDVI_post - NDVI_dry|
    "nonveg_ndvi_max": 0.20,
    "relelev_window_m": 500.0,
}
# Confidence grading of the RF arecanut map (refinement with DEM ancillary, as in the NRSC atlas)
ARECA_P_HIGH = 0.8
ARECA_P_MOD = 0.6
ARECA_MAX_SLOPE = 20.0
ARECA_MAX_RELELEV = 60.0
ARECA_CONF = {3: "High confidence", 2: "Moderate confidence", 1: "Possible (low confidence)"}
SAMPLES_PER_CLASS = 1500
BLOCK_SIZE_M = 1000
MIN_PATCH_HA = 0.1
LABELKIT_PER_STRATUM = 50  # strata: 3 arecanut confidence levels + 3 other classes = 300 points
CHIP_HALF_M = 300

# --- Field-check priority bands for YLD risk (percentile ranks within taluk) --
PRIORITY_BANDS = [(0.90, 1.01, "Top 10%"), (0.75, 0.90, "Next 15%"), (0.0, 0.75, "Remaining 75%")]


def ensure_dirs() -> None:
    for p in (RAW, BOUNDARY_DIR, BOUNDARY_SOURCE_DIR, IMAGERY, TABLES, FIGURES, MAPS, MODELS, LABELLING):
        p.mkdir(parents=True, exist_ok=True)
