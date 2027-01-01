import csv
import gzip
import tempfile
import unittest
import zipfile
from pathlib import Path

import duckdb

from scripts.check_machiaza import COLUMNS, inspect


def town(**fields):
    values = {
        "pref_code": "01",
        "lg_code": "012345",
        "machiaza_id": "0001001",
        "machiaza_type_code": "2",
        "rsdt_addr_code": "2",
        "rsdt_addr_type_code": "1",
        "oaza_cho_aka_flg": "0",
        "status_flg": "1",
        "kiban_flg": "0",
    }
    return values | fields


class MachiazaTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "input.csv"
        self.previous = self.root / "previous.zip"
        with zipfile.ZipFile(self.previous, "w") as archive:
            archive.writestr(
                "mt_town_all.csv",
                "lg_code,machiaza_id,rsdt_addr_flg\n"
                "012345,0001001,0\n012345,0001001,1\n012345,0001003,1\n022345,0001001,1\n",
            )

    def write(self, rows, columns=COLUMNS):
        with self.source.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    def test_changes_and_mixed_code(self):
        self.write(
            [
                town(),
                town(
                    machiaza_id="0001002",
                    rsdt_addr_code="1",
                    machiaza_type_code="6",
                    kyoto_st="通り名",
                    kyoto_st_gj="MJ000001_*",
                    oaza_cho_dist="01",
                    koaza_dist="02",
                    kiban_flg="",
                    rep_lon="135",
                    rep_lat="35",
                    efct_date="2026-01-01",
                    ablt_date="2026-12-31",
                ),
            ]
        )
        result = inspect(self.source, self.previous, self.root, sample=True)
        self.assertEqual(
            result["municipalities"],
            [
                {
                    "local_government_code": "012345",
                    "added": 1,
                    "removed": 1,
                    "changed_display": 0,
                    "mixed": 1,
                    "points": 1,
                    "with_abolition_date": 1,
                    "rows_new": 2,
                }
            ],
        )
        with duckdb.connect() as con:
            rows = con.execute(
                """
                SELECT machiaza_id, rsdt_addr_code, kiban_flg, kyoto_st, kyoto_st_gj,
                       oaza_cho_dist, koaza_dist, rep_lon, source_sha256
                FROM read_parquet(?) ORDER BY machiaza_id
            """,
                [str(self.root / "sample.parquet")],
            ).fetchall()
        self.assertEqual(
            rows,
            [
                ("0001001", "2", "0", None, None, None, None, None, result["sha256"]),
                (
                    "0001002",
                    "1",
                    None,
                    "通り名",
                    "MJ000001_*",
                    "01",
                    "02",
                    135.0,
                    result["sha256"],
                ),
            ],
        )

    def test_invalid_csv_keeps_last_result(self):
        target = self.root / "sample.parquet"
        target.write_bytes(b"previous")
        for rows, error in [
            ([], "空"),
            ([town(), town()], "重複"),
            ([town(lg_code="022345")], "lg_code"),
            ([town(machiaza_id="1001")], "machiaza_id"),
            ([town(rsdt_addr_code="3")], "rsdt_addr_code"),
            ([town(rsdt_addr_code="0")], "rsdt_addr_type_code"),
            ([town(rep_lat="30")], "coordinates"),
            ([town(rep_lon="181", rep_lat="30")], "coordinates"),
            ([town(kiban_flg="2")], "kiban_flg"),
            ([town(efct_date="2026-12-01", ablt_date="2026-01-01")], "dates"),
        ]:
            with self.subTest(error=error):
                self.write(rows)
                with self.assertRaisesRegex(ValueError, error):
                    inspect(self.source, self.previous, self.root, sample=True)
                self.assertEqual(target.read_bytes(), b"previous")
        self.write([town()], columns=COLUMNS[::-1])
        with self.assertRaisesRegex(ValueError, "ヘッダー"):
            inspect(self.source, self.previous, self.root, sample=True)

    def test_national_gzip(self):
        source = self.root / "input.csv.gz"
        self.write([town()])
        source.write_bytes(gzip.compress(self.source.read_bytes()))
        with self.assertRaisesRegex(ValueError, "47都道府県"):
            inspect(source, self.previous, self.root, sample=False)
        self.write(
            [
                town(
                    pref_code=f"{n:02d}",
                    lg_code=f"{n:02d}2345",
                    rsdt_addr_code="0",
                    rsdt_addr_type_code="",
                )
                for n in range(1, 48)
            ]
        )
        source.write_bytes(gzip.compress(self.source.read_bytes()))
        report = inspect(source, self.previous, self.root, sample=False)
        self.assertEqual(report["rows"], 47)
        self.assertEqual(report["municipalities"][0]["changed_display"], 1)
        target = self.root / "mt_machiaza.parquet"
        previous = target.read_bytes()
        source.write_bytes(source.read_bytes()[:-1])
        with self.assertRaises(EOFError):
            inspect(source, self.previous, self.root, sample=False)
        self.assertEqual(target.read_bytes(), previous)
