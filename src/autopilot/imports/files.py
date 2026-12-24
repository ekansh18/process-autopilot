"""Turns an uploaded file into a table of events, or an object-centric log."""

import csv
import gzip
import io
import json
import tempfile
from pathlib import Path

import pandas as pd
import pm4py
from pm4py.objects.ocel.obj import OCEL

from autopilot.imports.errors import CannotRead

MAX_BYTES = 50 * 1024 * 1024
FORMATS = ".xes, .xes.gz, .csv, .json, .jsonocel, .xmlocel, .xml, .sqlite"


def read_log(path: Path, name: str) -> pd.DataFrame | OCEL:
    """`name` is what the user called the file; its ending says how to read it."""
    ending = "".join(Path(name.lower()).suffixes[-2:])
    ending = ".xes.gz" if ending.endswith(".xes.gz") else Path(name.lower()).suffix
    readers = {
        ".xes": _xes,
        ".xes.gz": _zipped_xes,
        ".csv": _csv,
        ".json": _json,
        ".jsonocel": _json,
        ".xml": _xml,
        ".xmlocel": _xml,
        ".sqlite": _sqlite,
    }
    if ending not in readers:
        raise CannotRead(f"This file type is not supported. Use one of: {FORMATS}.")
    if path.stat().st_size > MAX_BYTES:
        raise CannotRead(f"The file is larger than {MAX_BYTES // 1024**2} MB.")
    if path.stat().st_size == 0:
        raise CannotRead("The file is empty.")
    try:
        return readers[ending](path)
    except CannotRead:
        raise
    except Exception as error:  # broken files make the readers fail in many different ways
        raise CannotRead(f"This file could not be read as {ending[1:]}.") from error


def refuse_unsafe_xml(path: Path) -> None:
    """XML can define shortcuts that read other files or grow until memory is full. Logs and
    models never need them."""
    data = path.read_bytes()
    if b"\x00" in data[:1000]:
        raise CannotRead("Save the XML file as UTF-8 first.")
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise CannotRead("XML files with a DOCTYPE are not accepted.")


def _xes(path: Path) -> pd.DataFrame:
    refuse_unsafe_xml(path)
    return pm4py.read_xes(str(path))


def _zipped_xes(path: Path) -> pd.DataFrame:
    with gzip.open(path) as file:
        data = file.read(4 * MAX_BYTES + 1)
    if len(data) > 4 * MAX_BYTES:
        raise CannotRead(f"The unpacked file is larger than {4 * MAX_BYTES // 1024**2} MB.")
    with tempfile.TemporaryDirectory() as folder:  # its own, so two imports never mix
        plain = Path(folder) / "unpacked.xes"
        plain.write_bytes(data)
        return _xes(plain)


def _xml(path: Path) -> OCEL | pd.DataFrame:
    refuse_unsafe_xml(path)
    if b"<trace" in path.read_bytes():
        return pm4py.read_xes(str(path))
    return pm4py.read_ocel2_xml(str(path))


def _sqlite(path: Path) -> OCEL:
    if not path.read_bytes().startswith(b"SQLite format 3\x00"):
        raise CannotRead("This is not an SQLite file.")
    return pm4py.read_ocel2_sqlite(str(path))


def _csv(path: Path) -> pd.DataFrame:
    text = _text(path)
    try:
        separator = csv.Sniffer().sniff(text[:20_000], delimiters=",;\t|").delimiter
    except csv.Error:
        separator = ","
    return pd.read_csv(io.StringIO(text), sep=separator, dtype=str, skipinitialspace=True)


def _json(path: Path) -> pd.DataFrame | OCEL:
    data = json.loads(_text(path))
    if isinstance(data, dict) and "objectTypes" in data and "eventTypes" in data:
        return pm4py.read_ocel2_json(str(path))
    if isinstance(data, dict):
        data = data.get("events")
    if not isinstance(data, list) or not data or not all(isinstance(row, dict) for row in data):
        raise CannotRead("The JSON must be OCEL 2.0, or a list of events like [{...}, {...}].")
    return pd.json_normalize(data)


def _text(path: Path) -> str:
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # what Excel often writes
