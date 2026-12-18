"""Checks on the packaged Tableau workbook that its schema cannot make."""
import io
import re
import xml.etree.ElementTree as ET
import zipfile

import pandas as pd
import pytest

from pss.tableau import DASHBOARDS, OUT, SHEETS, WORKBOOK, sheets_in


@pytest.fixture(scope="module")
def package():
    with zipfile.ZipFile(OUT / WORKBOOK) as z:
        return {n: z.read(n) for n in z.namelist()}


@pytest.fixture(scope="module")
def workbook(package):
    return ET.fromstring(package["price_sensitive_shoppers.twb"])


def test_every_data_source_matches_its_file(package, workbook):
    for source in workbook.findall("./datasources/datasource"):
        connection = source.find(".//connection[@class='textscan']")
        raw = package[f"{connection.get('directory')}/{connection.get('filename')}"]
        declared = [c.get("name") for c in source.findall("./connection/relation/columns/column")]
        assert declared == list(pd.read_csv(io.BytesIO(raw)).columns)


def test_every_field_on_a_sheet_is_declared(workbook):
    for sheet in workbook.findall("./worksheets/worksheet"):
        declared = {i.get("name") for i in sheet.iter("column-instance")}
        columns = {c.get("name") for c in sheet.findall(".//datasource-dependencies/column")}
        text = ET.tostring(sheet.find("table"), encoding="unicode")
        used = set(re.findall(r"\[federated\.\w+\]\.(\[[^\]]+\])", text))
        assert used and used <= declared, sheet.get("name")
        assert {i.get("column") for i in sheet.iter("column-instance")} <= columns


def test_every_colour_belongs_to_a_real_value(package, workbook):
    for source in workbook.findall("./datasources/datasource"):
        encoding = source.find(".//encoding[@attr='color']")
        if encoding is None:
            continue
        table, column = source.get("name").split(".")[1], encoding.get("field").split(":")[1]
        values = set(pd.read_csv(io.BytesIO(package[f"Data/pss/{table}.csv"]))[column])
        assert {b.text.strip('"') for b in encoding.iter("bucket")} == values


def test_every_sheet_is_on_a_dashboard():
    placed = [s for d in DASHBOARDS for s in sheets_in(d[5])]
    assert sorted(placed) == sorted(s.name for s in SHEETS)


def test_dashboard_parts_stay_inside_the_page(workbook):
    for zone in workbook.iter("zone"):
        x, y, w, h = (int(zone.get(k)) for k in "xywh")
        assert min(x, y) >= 0 and w > 0 and h > 0
        assert x + w <= 100_010 and y + h <= 100_010


def test_tableau_public_can_open_it(package, workbook):
    """Tableau Public only opens workbooks that read extracts, and needs a window to open on."""
    for source in workbook.findall("./datasources/datasource"):
        extract = source.find("./extract")
        assert extract is not None and extract.get("enabled") == "true", source.get("name")
        assert extract.find("connection").get("dbname") in package
        layout = source.find("./layout")
        assert layout.get("dim-percentage") and layout.get("measure-percentage")
    windows = workbook.findall("./windows/window")
    assert windows[-1].get("class") == "dashboard" and windows[-1].find("active") is not None
    assert {w.get("name") for w in windows} == {s.name for s in SHEETS} | {d[0] for d in DASHBOARDS}
    manifest = {child.tag for child in workbook.find("document-format-change-manifest")}
    # simple-id is only read when the manifest says the workbook tracks sheet and window identifiers
    assert {"SheetIdentifierTracking", "WindowsPersistSimpleIdentifiers"} <= manifest


def test_every_dashboard_has_the_same_size(workbook):
    """Tableau Public shows every tab in one frame, so a taller dashboard gets its bottom cut off."""
    sizes = {(d.find("size").get("maxwidth"), d.find("size").get("maxheight")) for d in workbook.iter("dashboard")}
    assert len(sizes) == 1


def test_category_labels_fit(package):
    categories = pd.read_csv(io.BytesIO(package["Data/pss/australia_categories.csv"])).category
    assert categories.str.len().max() <= 24
