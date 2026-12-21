"""Loaders that turn the raw downloads in data/raw/ into tidy Pennsylvania tables.

Every function returns county rows keyed by a 5-digit `fips` string (42001…42133).
Nothing here models anything: it only parses, filters to PA, and labels columns.
"""

import io
import json
from functools import cache
from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile

import polars as pl
import shapefile
from openpyxl import load_workbook

# Raw downloads live in the repo-root data/ folder (gitignored there).
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
PA = "42"


# --- Census Building Permits Survey ------------------------------------------

BPS_COLUMNS = [
    "year", "state", "county", "region", "division", "name",
    *(f"{kind}_{m}" for kind in ("u1", "u2", "u34", "u5p") for m in ("bldgs", "units", "value")),
    *(f"{kind}_{m}_rep" for kind in ("u1", "u2", "u34", "u5p") for m in ("bldgs", "units", "value")),
]


def bps_county() -> pl.DataFrame:
    """Annual permits by county and structure size (estimates incl. imputation).

    `*_rep` columns are what permit offices actually reported; the plain columns
    add Census imputation for non-reporting offices and are the usual series.
    """
    frames = []
    for path in sorted((RAW / "bps_county").glob("co*a.txt")):
        # Two header rows, and some years add a blank spacer row: keep data rows only.
        rows = [ln for ln in path.read_text(encoding="latin-1").splitlines() if ln[:4].isdigit()]
        df = pl.read_csv(
            io.StringIO("\n".join(rows)), has_header=False, new_columns=BPS_COLUMNS,
            infer_schema=False, truncate_ragged_lines=True,
        )
        frames.append(df.filter(pl.col("state") == PA))
    numeric = [c for c in BPS_COLUMNS if c not in ("state", "county", "name")]
    return (
        pl.concat(frames)
        .with_columns(pl.col(numeric).str.strip_chars().cast(pl.Int64))
        .with_columns(
            fips=pl.col("state") + pl.col("county"),
            name=pl.col("name").str.strip_chars().str.replace(r" County$", ""),
            units_total=pl.sum_horizontal("u1_units", "u2_units", "u34_units", "u5p_units"),
            units_2to4=pl.sum_horizontal("u2_units", "u34_units"),
        )
        .select("fips", "name", "year", "units_total", "u1_units", "units_2to4",
                "u2_units", "u34_units", "u5p_units", "u1_value", "u2_value",
                "u34_value", "u5p_value")
        .sort("fips", "year")
    )


# --- ACS 5-year summary file --------------------------------------------------

@cache
def acs_labels() -> dict[str, str]:
    """Map 'B25024_E002' -> 'Units in Structure: 1, detached'."""
    shells = pl.read_csv(RAW / "acs5_2024" / "ACS20245YR_Table_Shells.txt",
                         separator="|", infer_schema=False)
    out = {}
    for row in shells.iter_rows(named=True):
        table, line = row["Unique ID"].split("_")
        out[f"{table}_E{line}"] = f"{row['Title']}: {row['Label']}"
    return out


def acs_table(table: str, moe: bool = False) -> pl.DataFrame:
    """One ACS table for PA counties; estimate columns `B25024_E001`…, MOE `_M` optional."""
    path = RAW / "acs5_2024" / f"acsdt5y2024-{table.lower()}.dat"
    df = (
        pl.scan_csv(path, separator="|", infer_schema=False)
        .filter(pl.col("GEO_ID").str.starts_with(f"0500000US{PA}"))
        .collect()
    )
    keep = [c for c in df.columns if c != "GEO_ID" and (moe or "_E" in c)]
    return df.select(
        fips=pl.col("GEO_ID").str.slice(-5),
        **{c: pl.col(c).cast(pl.Float64, strict=False) for c in keep},
    )


def acs_county() -> pl.DataFrame:
    """Housing-stock and market indicators per PA county from ACS 2020–2024."""
    t = {name: acs_table(name) for name in (
        "B01003", "B19013", "B25001", "B25002", "B25003", "B25004",
        "B25024", "B25034", "B25064", "B25077")}
    units_in_structure = t["B25024"].select(
        "fips",
        units_in_structure_total="B25024_E001",
        sf_detached="B25024_E002",
        sf_attached="B25024_E003",
        u2="B25024_E004",
        u3_4="B25024_E005",
        u5_9="B25024_E006",
        u10_19="B25024_E007",
        u20_49="B25024_E008",
        u50p="B25024_E009",
        mobile_home="B25024_E010",
    )
    year_built = t["B25034"].select(
        "fips",
        built_2020_later="B25034_E002",
        built_2010_2019="B25034_E003",
        built_2000_2009="B25034_E004",
        built_1990s="B25034_E005",
        built_1980s="B25034_E006",
        built_1970s="B25034_E007",
        built_1960s="B25034_E008",
        built_1950s="B25034_E009",
        built_1940s="B25034_E010",
        built_pre1940="B25034_E011",
    )
    df = (
        t["B01003"].select("fips", population="B01003_E001")
        .join(t["B19013"].select("fips", median_hh_income="B19013_E001"), on="fips")
        .join(t["B25001"].select("fips", housing_units="B25001_E001"), on="fips")
        .join(t["B25002"].select("fips", occupied="B25002_E002", vacant="B25002_E003"), on="fips")
        .join(t["B25003"].select("fips", owner_occ="B25003_E002", renter_occ="B25003_E003"), on="fips")
        .join(t["B25004"].select(
            "fips", vacant_for_rent="B25004_E002", vacant_for_sale="B25004_E004",
            vacant_seasonal="B25004_E006", vacant_other="B25004_E008"), on="fips")
        .join(t["B25064"].select("fips", median_gross_rent="B25064_E001"), on="fips")
        .join(t["B25077"].select("fips", median_home_value="B25077_E001"), on="fips")
        .join(units_in_structure, on="fips")
        .join(year_built, on="fips")
    )
    return df.with_columns(
        share_sf_detached=pl.col("sf_detached") / pl.col("units_in_structure_total"),
        share_sf=(pl.col("sf_detached") + pl.col("sf_attached")) / pl.col("units_in_structure_total"),
        share_2to4=(pl.col("u2") + pl.col("u3_4")) / pl.col("units_in_structure_total"),
        share_pre1980=pl.sum_horizontal(
            "built_1970s", "built_1960s", "built_1950s", "built_1940s", "built_pre1940")
            / pl.col("housing_units"),
        share_pre1940=pl.col("built_pre1940") / pl.col("housing_units"),
        vacancy_rate=pl.col("vacant") / pl.col("housing_units"),
        renter_share=pl.col("renter_occ") / pl.col("occupied"),
        value_to_income=pl.col("median_home_value") / pl.col("median_hh_income"),
    )


# --- BLS QCEW construction ----------------------------------------------------

def qcew_construction() -> pl.DataFrame:
    """Private construction (NAICS 23) establishments, jobs and pay by county-year.

    Rows with disclosure_code 'N' are suppressed by BLS (small counties); their
    zeros are set to null so they are not mistaken for "no construction jobs".
    """
    frames = []
    for path in sorted((RAW / "qcew_construction").glob("*_23.csv")):
        df = pl.read_csv(path, infer_schema=False)
        frames.append(df.filter(
            pl.col("area_fips").str.starts_with(PA)
            & (pl.col("area_fips") != "42000")
            & (pl.col("own_code") == "5")       # private ownership
            & (pl.col("agglvl_code") == "74")   # county x NAICS sector
        ))
    suppressed = pl.col("disclosure_code") == "N"
    return (
        pl.concat(frames)
        .select(
            fips=pl.col("area_fips"),
            year=pl.col("year").cast(pl.Int32),
            suppressed=suppressed,
            constr_estabs=pl.when(~suppressed).then(pl.col("annual_avg_estabs").cast(pl.Int64)),
            constr_jobs=pl.when(~suppressed).then(pl.col("annual_avg_emplvl").cast(pl.Int64)),
            constr_avg_pay=pl.when(~suppressed).then(pl.col("avg_annual_pay").cast(pl.Int64)),
        )
        .sort("fips", "year")
    )


# --- FHFA HPI -----------------------------------------------------------------

def fhfa_hpi() -> pl.DataFrame:
    """Annual all-transactions HPI per PA county ('.' = too few sales -> null)."""
    workbook = load_workbook(RAW / "fhfa_hpi_county" / "hpi_at_county.xlsx",
                             read_only=True, data_only=True)
    try:
        rows = workbook.worksheets[0].iter_rows(min_row=6, values_only=True)
        header = next(rows)
        state = header.index("State")
        fips = header.index("FIPS code")
        year = header.index("Year")
        annual = header.index("Annual Change (%)")
        base = header.index("HPI with 2000 base")
        county_years = [
            (str(row[fips]), row[year], str(row[annual]), str(row[base]))
            for row in rows if row[state] == "PA"
        ]
    finally:
        workbook.close()
    return (
        pl.DataFrame(
            county_years,
            schema={"fips": pl.String, "year": pl.Int32,
                    "hpi_annual_change": pl.String, "hpi_2000_base": pl.String},
            orient="row",
        )
        .with_columns(pl.col("hpi_annual_change", "hpi_2000_base").cast(pl.Float64, strict=False))
        .sort("fips", "year")
    )


# --- Geography ----------------------------------------------------------------

COUNTY_ARCHIVE = RAW / "county_boundaries" / "cb_2024_us_county_500k.zip"
GEOGRAPHY_SNAPSHOT = RAW.parent / "reference" / "dashboard-geography.json"


@cache
def dashboard_geography() -> dict:
    """Load the versioned Census-derived boundaries and basemap used for display."""
    return json.loads(GEOGRAPHY_SNAPSHOT.read_text(encoding="utf-8"))


def counties() -> pl.DataFrame:
    """Read Pennsylvania county attributes from the matching Census archive."""
    reference = dashboard_geography()
    with COUNTY_ARCHIVE.open("rb") as source:
        if (COUNTY_ARCHIVE.name != reference["source"]["file"]
                or file_digest(source, "sha256").hexdigest() != reference["source"]["sha256"]):
            raise ValueError(
                "The Census county archive differs from the dashboard geography source. "
                "Verify the archive and the snapshot in data/reference/."
            )

    feature_ids = {feature["id"] for feature in reference["countyBoundaries"]["features"]}
    fields = ["STATEFP", "GEOID", "NAME", "ALAND"]
    with ZipFile(COUNTY_ARCHIVE) as archive, archive.open(COUNTY_ARCHIVE.with_suffix(".dbf").name) as dbf:
        with shapefile.Reader(dbf=dbf) as reader:
            rows = [
                {"fips": row["GEOID"], "name": row["NAME"], "land_sqmi": row["ALAND"] / 2_589_988.11}
                for row in reader.iterRecords(fields=fields)
                if row["STATEFP"] == PA
            ]
    if {row["fips"] for row in rows} != feature_ids:
        raise ValueError("The Census county IDs differ from the dashboard geography.")
    return pl.DataFrame(rows, schema={"fips": pl.String, "name": pl.String, "land_sqmi": pl.Float64})
