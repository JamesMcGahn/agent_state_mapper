from zipfile import ZipFile

import pytest
from openpyxl import Workbook

from agent_state_mapper.errors.file import InvalidCSVFormatError
from agent_state_mapper.services.file import CSVFileService


@pytest.mark.parametrize("bom", ["", "\ufeff"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_physical_lines_and_read_only_access(cli, write_csv, header, bom, newline):
    last = 'East,Available,"Ready, ""now""",01,TrUe'
    text = newline.join([bom + header, '"unclosed', "", last, ""])
    path = write_csv(text)
    data = CSVFileService(cli).read(path)
    assert data.headers == header
    assert data.has_bom is bool(bom)
    assert [r.line_num for r in data.rows] == [2, 3, 4]
    bad, blank, valid = data.rows
    assert bad.row is None and bad.parse_error
    assert blank.row == [] and blank.parse_error is None
    assert valid.row == ["East", "Available", 'Ready, "now"', "01", "TrUe"]
    assert valid.raw_line == last + newline
    assert path.read_bytes() == text.encode()


@pytest.mark.parametrize("contents", ["", "\n"])
def test_missing_header(cli, write_csv, contents):
    data = CSVFileService(cli).read(write_csv(contents))
    assert data.headers == "" and data.rows == []


def test_blank_first_line_is_not_skipped(cli, write_csv, header):
    data = CSVFileService(cli).read(write_csv("\n" + header))
    assert data.headers == ""
    assert data.rows[0].line_num == 2
    assert data.rows[0].row == header.split(",")


def test_renamed_workbook(cli, tmp_path, header):
    path = tmp_path / "review.xlsx"
    book = Workbook()
    book.active.append(header.split(","))
    book.save(path)
    renamed = path.rename(path.with_suffix(".csv"))
    original = renamed.read_bytes()
    with pytest.raises(InvalidCSVFormatError):
        CSVFileService(cli).read(renamed)
    assert renamed.read_bytes() == original


def test_zip_container(cli, tmp_path):
    path = tmp_path / "archive.csv"
    with ZipFile(path, "w") as archive:
        archive.writestr("data.txt", "hello")
    with pytest.raises(InvalidCSVFormatError):
        CSVFileService(cli).read(path)


def test_ole_signature(cli, write_csv):
    path = write_csv(bytes.fromhex("d0cf11e0a1b11ae1"))
    with pytest.raises(InvalidCSVFormatError):
        CSVFileService(cli).read(path)


def test_invalid_encoding(cli, write_csv):
    with pytest.raises(UnicodeDecodeError):
        CSVFileService(cli).read(write_csv(b"\xff\xfe"))


def test_missing_file(cli, tmp_path):
    with pytest.raises(OSError):
        CSVFileService(cli).read(tmp_path / "missing.csv")


def test_utf8_and_quoted_last_field_without_final_newline(cli, write_csv, header):
    last = '"Montréal ""Est""",Prêt,Disponible,01,"false"'
    data = CSVFileService(cli).read(write_csv(header + "\r" + last))
    assert data.headers == header
    (row,) = data.rows
    assert row.line_num == 2
    assert row.raw_line == last
    assert row.parse_error is None
    assert row.row == ['Montréal "Est"', "Prêt", "Disponible", "01", "false"]
