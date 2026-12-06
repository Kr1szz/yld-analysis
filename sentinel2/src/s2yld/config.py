"""Central configuration: paths, study area, seasons, thresholds and seeds."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
BOUNDARY_DIR = DATA / "boundaries"
BOUNDARY_SOURCE_DIR = BOUNDARY_DIR / "source"
OUTPUTS = ROOT.parent / "outputs"  # repository-level outputs/ folder (one subfolder per stage)
OUT = OUTPUTS / "sentinel2"
SOURCE_PDF = RAW / "Sringeri_3Y_Dataset.pdf"
POINTS_CSV = RAW / "sringeri_points.csv"

# --- Study areas (AOIs) -------------------------------------------------------
# Defined in sentinel2/aois.yaml (enabled AOIs -> AOIS, disabled templates -> AOI_TEMPLATES). Per-AOI names
# and folders are bound by set_aoi(); modules read them at call time.
AOIS_FILE = ROOT / "aois.yaml"
DEFAULT_YEARS = tuple(range(2018, 2027))   # dry seasons 2018-2026 (2018: first usable S2 L2A year here); an AOI
                                           # may set start_year in aois.yaml. Label years stay BASELINE/FINAL_YEAR.
LAST_MONTH = "2026-11"                     # last complete month of data: monthly series and seasons end here
# Dry-season composite recipe. FULL_YEARS (the published 2023-2025 composites, which hold the classifier years and
# the plantation season) use 10 m from the 12 clearest dates; the other years are built at 20 m from the 6
# clearest dates (about 5-6x less download; enough for yearly index and change maps).
FULL_YEARS = (2023, 2024, 2025)
BACKFILL_RESOLUTION, BACKFILL_MAX_DATES = 20, 6


def shown_years(years) -> list[int]:
    """Years drawn side by side on a map: all of them up to three, else the first, middle and last."""
    ys = sorted(years)
    return ys if len(ys) <= 3 else [ys[0], ys[len(ys) // 2], ys[-1]]


def season_complete(year: int, months) -> bool:
    """False for a season that ends after LAST_MONTH (e.g. Oct-Dec 2026 on 5 December 2026)."""
    return f"{year}-{max(months):02d}" <= LAST_MONTH


S3_ALL_PRODUCTS = ("syn", "lfr", "lst")


def load_aois(path: Path = AOIS_FILE) -> tuple[str, dict, dict]:
    """(state name, enabled AOIs, disabled templates); aliases as tuples, as the code has always used them."""
    import yaml
    doc = yaml.safe_load(Path(path).read_text())
    enabled, templates = {}, {}
    for key, a in doc["aois"].items():
        entry = {"taluk": a["taluk"], "taluk_aliases": tuple(a.get("taluk_aliases", ())),
                 "district": a["district"], "district_aliases": tuple(a.get("district_aliases", ())),
                 "has_points": bool(a.get("has_points", False))}
        if a.get("boundary_file"):
            entry["boundary_file"] = a["boundary_file"]
        if a.get("start_year"):
            entry["start_year"] = int(a["start_year"])
        if not a.get("in_all", True):
            entry["in_all"] = False
        if a.get("s3_products"):
            bad = set(a["s3_products"]) - set(S3_ALL_PRODUCTS)
            if bad or "syn" not in a["s3_products"]:
                raise ValueError(f"{key}: s3_products must include syn and use only {S3_ALL_PRODUCTS}, got {a['s3_products']}")
            entry["s3_products"] = tuple(p for p in S3_ALL_PRODUCTS if p in a["s3_products"])
        (enabled if a.get("enabled", True) else templates)[key] = entry
    return doc.get("state", "Karnataka"), enabled, templates


def years_for(a: dict) -> tuple[int, ...]:
    """Dry-season years of an AOI: DEFAULT_YEARS, or start_year .. the last default year."""
    return tuple(range(a["start_year"], max(DEFAULT_YEARS) + 1)) if a.get("start_year") else DEFAULT_YEARS


STATE_NAME, AOIS, AOI_TEMPLATES = load_aois()
ALL_AOIS = [k for k, a in AOIS.items() if a.get("in_all", True)]   # what --aoi all runs
AOI = "sringeri"
TALUK_NAME = DISTRICT_NAME = ""
TALUK_ALIASES = DISTRICT_ALIASES = ()
HAS_POINTS = True
BOUNDARY_FILE = None
S3_PRODUCTS = S3_ALL_PRODUCTS   # Sentinel-3 products built for the AOI (aois.yaml s3_products; SYN always)
IMAGERY = TABLES = FIGURES = MAPS = MODELS = LABELLING = OUT
S1_OUT = S3_OUT = EXP_OUT = CMP_OUT = COMBINED_OUT = OUTPUTS
BOUNDARIES_GPKG = BOUNDARY_DIR / "admin_boundaries.gpkg"


def set_aoi(name: str) -> None:
    """Bind the per-AOI names and output folders (data/imagery/<aoi>, ../outputs/sentinel2/<aoi>/...)."""
    global AOI, TALUK_NAME, TALUK_ALIASES, DISTRICT_NAME, DISTRICT_ALIASES, HAS_POINTS, BOUNDARY_FILE, YEARS
    global S3_PRODUCTS
    global IMAGERY, TABLES, FIGURES, MAPS, MODELS, LABELLING, BOUNDARIES_GPKG
    global S1_OUT, S3_OUT, EXP_OUT, CMP_OUT, COMBINED_OUT
    if name in AOI_TEMPLATES:
        raise ValueError(f"AOI {name!r} is a disabled template in {AOIS_FILE.name}; set enabled: true to run it")
    if name not in AOIS:
        raise ValueError(f"Unknown AOI {name!r}; choose from {sorted(AOIS)}")
    a = AOIS[name]
    AOI = name
    TALUK_NAME, TALUK_ALIASES = a["taluk"], a["taluk_aliases"]
    DISTRICT_NAME, DISTRICT_ALIASES = a["district"], a["district_aliases"]
    HAS_POINTS = a["has_points"]
    YEARS = years_for(a)
    S3_PRODUCTS = a.get("s3_products", S3_ALL_PRODUCTS)
    BOUNDARY_FILE = ROOT / a["boundary_file"] if a.get("boundary_file") else None
    IMAGERY = DATA / "imagery" / name
    tag = globals()["run_tag"]() if "run_tag" in globals() else ""   # defined below; "" at import time
    root = "temporal" if "_labels_" in tag else "evaluation"     # label-year runs vs CV-blocking runs
    base = OUTPUTS / root / name / tag if tag else OUT / name
    TABLES, FIGURES, MAPS, MODELS, LABELLING = (base / "tables", base / "figures", base / "maps",
                                                base / "models", base / "labelling")
    BOUNDARIES_GPKG = BOUNDARY_DIR / f"admin_boundaries_{name}.gpkg"
    # multi-sensor extension: one folder per stage and taluk, created lazily by the writers
    S1_OUT, S3_OUT = OUTPUTS / "sentinel1" / name, OUTPUTS / "sentinel3" / name
    EXP_OUT, CMP_OUT = OUTPUTS / "experiments" / name, OUTPUTS / "comparison" / name
    COMBINED_OUT = OUTPUTS / "combined" / name


def variant_dir(variant: str, kind: str | None = None) -> Path:
    """outputs/experiments/<aoi>/<variant>[/<kind>] (kind: maps, figures, tables, models). Not created here."""
    if variant not in VARIANT_SETS:
        raise ValueError(f"Unknown variant {variant!r}; choose from {sorted(VARIANT_SETS)}")
    base = EXP_OUT / variant
    return base / kind if kind else base


def combined_variant_dir(window: str, rain_source: str) -> Path:
    """outputs/combined/<aoi>/variants/<window>_<rain_source> (the flat combined files stay untouched)."""
    if window not in COMBINED_WINDOWS or rain_source not in FUSION_RAIN_SOURCES:
        raise ValueError(f"window must be one of {COMBINED_WINDOWS}, rain source one of {FUSION_RAIN_SOURCES}")
    return COMBINED_OUT / "variants" / f"{window.replace('+', '_')}_{rain_source}"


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
# YEARS (dry-season composite years) is bound per AOI by set_aoi(): DEFAULT_YEARS unless aois.yaml sets start_year
DRY_MONTHS = (1, 2, 3, 4)  # Jan-Apr, clear-sky season used for composites
POST_MONSOON_MONTHS = (10, 11, 12)  # Oct-Dec, second clear-ish season (plantation phenology)
PLANTATION_YEAR = 2025  # dry season of this year + post-monsoon of the year before

COMPOSITE_BUFFER_M = 1000
MONSOON_MONTHS = (6, 7, 8, 9)  # Jun-Sep: ~86% of Sringeri's annual rain, almost no clear optical data

# --- Multi-sensor extension (every option off by default = the published Sentinel-2 results) -------------
SENSORS = ("s2",)  # default sensor set
S1_ORBIT_STATE = "descending"  # the taluks only have S1A descending passes (relative orbit 63) in 2023-25
S1_POINT_WINDOW = 3  # 3 x 3 pixels of 10 m around each GEE point, averaged in linear power
S1_SEASON_RES = 20  # m; seasonal radar composites (the YLD pixel features are computed at 20 m)
S3_SYN_COLLECTION = "sentinel-3-synergy-syn-l2-netcdf"  # OLCI+SLSTR surface reflectance, ~300 m
S3_LFR_COLLECTION = "sentinel-3-olci-lfr-l2-netcdf"  # OLCI land products (OTCI, GIFAPAR), ~300 m
S3_LST_COLLECTION = "sentinel-3-slstr-lst-l2-netcdf"  # SLSTR land surface temperature, ~1 km
S3_MAX_SCENES_PER_SEASON = 12
# Sentinel-1 days / Sentinel-3 scenes read at once. The reads wait on the network, not the CPU; results do not
# depend on it (each scene is read on its own and combined in date order). YLD_READ_WORKERS overrides.
READ_WORKERS = max(1, int(os.environ.get("YLD_READ_WORKERS", "4")))
# Wall-clock limit for one Sentinel-3 scene read, network retries included (their waits add up to 14 min). One SYN
# scene takes about 4-5 min alone and far longer with four reads sharing a slow link, so the limit is generous: it
# only stops reads that are truly stuck, which are killed and retried once after the others, then skipped.
# YLD_S3_SCENE_TIMEOUT overrides.
S3_SCENE_TIMEOUT = float(os.environ.get("YLD_S3_SCENE_TIMEOUT", "3600"))
S3_LST_OVERPASS = "day"
S3_LST_MAX_UNCERTAINTY_K = 2.0
S3_GRID_RES = {"syn": 300, "lfr": 300, "lst": 1000}  # m; coarse products are covariates, never garden maps
# Variants of the ablation experiments and the sensor comparison: name -> (sensors, description)
SENSOR_SETS = {
    "baseline": (("s2",), "Sentinel-2 only (published behaviour)"),
    "s1": (("s2", "s1"), "Sentinel-2 + Sentinel-1 radar"),
    "s3opt": (("s2", "s3opt"), "Sentinel-2 + Sentinel-3 optical (SYN/OLCI, 300 m)"),
    "lst": (("s2", "lst"), "Sentinel-2 + Sentinel-3 SLSTR land surface temperature (1 km)"),
    "s1_lst": (("s2", "s1", "lst"), "Sentinel-2 + Sentinel-1 + LST"),
    "all": (("s2", "s1", "s3opt", "lst"), "All sensors"),
    "s2_only": (("s2",), "Sentinel-2 alone (for the plantation map: also without the Sentinel-1 ancillary)"),
    "s1_only": (("s1",), "Sentinel-1 alone (comparison only)"),
    "s3opt_only": (("s3opt",), "Sentinel-3 optical alone (comparison only)"),
}
# Improvements round (Phases C-E): feature groups compared with the same baseline, folds and grids.
# "spread" is computed inside each CV fold from training labels only (spread.fold_features).
FEATURE_SETS = {
    "hydro": (("s2", "hydro"), "Sentinel-2 + drainage and waterlogging covariates (DEM 30 m, OSM, SoilGrids 250 m)"),
    "spread": (("s2", "spread"), "Sentinel-2 + neighbourhood at-risk context (inside each CV fold)"),
    "hydro_spread": (("s2", "hydro", "spread"), "Sentinel-2 + drainage covariates + neighbourhood context"),
    "timeseries": (("s2", "timeseries"), "Sentinel-2 + monthly time-series features (harmonics, trends, breaks)"),
    "rain": (("s2", "rain"), "Sentinel-2 + CHIRPS monsoon-2023 rainfall features (5 km, before the predictor cutoff)"),
    "hydro_rain": (("s2", "hydro", "rain"), "Sentinel-2 + drainage covariates + CHIRPS rainfall features"),
}
FOLD_FEATURE_GROUPS = ("spread",)
VARIANT_SETS = {**SENSOR_SETS, **FEATURE_SETS}


def register_variant(name: str, sensors: tuple, description: str) -> None:
    """Add a run-time variant (e.g. hydro + the best sensor set) to the improvements registry."""
    FEATURE_SETS[name] = (tuple(sensors), description)
    VARIANT_SETS[name] = FEATURE_SETS[name]


PRIMARY_COMPARISONS = {
    "P1": "YLD classifier: baseline (s2) vs s1; Random Forest kappa and At-risk recall",
    "P2": "Fusion: dry vs dry+monsoon window; fused Random Forest kappa and At-risk recall, each vs its own baseline",
}
COMBINED_WINDOWS = ("dry", "dry+monsoon")
FUSION_RAIN_SOURCES = ("forecast", "era5")
SCALE_NOTE = ("Sentinel-3 optical (~300 m) and SLSTR LST (~1 km) cells span many gardens: they are used as "
              "covariates and for comparison only, never for garden-level mapping.")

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
DEFAULT_LABEL_YEARS = (BASELINE_YEAR, FINAL_YEAR)
LABEL_BASE_YEAR = BASELINE_YEAR  # start of the label change; BASELINE_YEAR / MID_YEAR are the predictor years


def set_label_years(base: int, final: int) -> None:
    """Proxy-label years (Improvements, Phase A): label = change from ``base`` to ``final``; predictors are always
    the two years before ``final`` (BASELINE_YEAR, MID_YEAR), so ``base`` must be ``final - 2`` or earlier, e.g.
    (2018, 2025): label = 2018-to-2025 decline, predictors 2023 and 2024. Read at call time by
    labels.derive_labels and features.classification_features; the default (2023, 2025) is the published setting."""
    global BASELINE_YEAR, MID_YEAR, FINAL_YEAR, LABEL_BASE_YEAR
    if final - base < 2:
        raise ValueError(f"the label base year must be at least two years before {final} "
                         f"(predictors = the two years before {final})")
    BASELINE_YEAR, MID_YEAR, FINAL_YEAR, LABEL_BASE_YEAR = final - 2, final - 1, final, base


POINT_SOURCE = "gee"  # "pc": the Planetary Computer point table (Phase A), never mixed with the GEE export


CV_BLOCKS = "kmeans"  # "range": grid blocks of the variogram range (Phase F, outputs/evaluation/<taluk>/cv_range/)


def run_tag() -> str:
    """'' for the published setting. Otherwise e.g. 'pc_labels_2024_2026' (outputs/temporal/<taluk>/<tag>/) or
    'cv_range' (outputs/evaluation/<taluk>/<tag>/); both parts are joined when both are set."""
    parts = []
    if (LABEL_BASE_YEAR, FINAL_YEAR) != DEFAULT_LABEL_YEARS or POINT_SOURCE != "gee":
        parts.append(f"{POINT_SOURCE}_labels_{LABEL_BASE_YEAR}_{FINAL_YEAR}")
    if CV_BLOCKS != "kmeans":
        parts.append(f"cv_{CV_BLOCKS}")
    return "_".join(parts)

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
# Field-label tooling (Improvements B): 9 strata (priority band x uncertainty tercile)
USE_MANIFEST = False                # --use-manifest: replay the recorded STAC items (manifest.py)
FIELDPLAN_PER_STRATUM = 10          # -> 90 visits
FIELDPLAN_MIN_SPACING_M = 300.0
FIELD_SEVERITY_THRESHOLD = 2        # yld_severity >= this -> at risk


def ensure_dirs() -> None:
    for p in (RAW, BOUNDARY_DIR, BOUNDARY_SOURCE_DIR, IMAGERY, TABLES, FIGURES, MAPS, MODELS, LABELLING):
        p.mkdir(parents=True, exist_ok=True)
