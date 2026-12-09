"""Kleiner XLSX-Leser nur mit der Standardbibliothek (openpyxl ist am PC nicht installiert).

sheets(path) -> {Blattname: Pfad im Archiv};  rows(path, blatt) -> Zeilen als Listen (Zahlen als float, Text als str).
Excel-Datumswerte bleiben Seriennummern (Tage seit 1899-12-30).
"""
from __future__ import annotations

import re
import zipfile
from xml.etree import ElementTree as ET

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def sheets(path) -> dict:
    z = zipfile.ZipFile(path)
    rel = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for s in ET.fromstring(z.read("xl/workbook.xml")).iter(NS + "sheet"):
        t = rel[s.get(RNS + "id")]
        out[s.get("name")] = t.lstrip("/") if t.startswith("/") else "xl/" + t
    return out


def _shared(z) -> list:
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    out = []
    for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(NS + "si"):
        out.append("".join(t.text or "" for t in si.iter(NS + "t")))
    return out


def _col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def rows(path, sheet_path: str, max_rows: int | None = None):
    z = zipfile.ZipFile(path)
    ss = _shared(z)
    n = 0
    with z.open(sheet_path) as f:
        for _, el in ET.iterparse(f):
            if el.tag != NS + "row":
                continue
            row = []
            for c in el.iter(NS + "c"):
                i = _col(c.get("r")) if c.get("r") else len(row)
                v = c.find(NS + "v")
                t = c.get("t")
                if t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter(NS + "t"))
                elif v is None or v.text is None:
                    val = None
                elif t == "s":
                    val = ss[int(v.text)]
                elif t in ("str", "b", "e"):
                    val = v.text
                else:
                    try:
                        val = float(v.text)
                    except ValueError:
                        val = v.text
                while len(row) < i:
                    row.append(None)
                row.append(val)
            yield row
            el.clear()
            n += 1
            if max_rows and n >= max_rows:
                return
