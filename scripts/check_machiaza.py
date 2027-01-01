"""新しい町字CSVをローカルで検査し、旧版と比較する。公開用データは変更しない。"""

import argparse
import csv
import gzip
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import duckdb

COLUMNS = [
    "pref_code",
    "lg_code",
    "machiaza_id",
    "machiaza_type_code",
    "pref",
    "pref_kana",
    "pref_roma",
    "county",
    "county_kana",
    "county_roma",
    "city",
    "city_kana",
    "city_roma",
    "ward",
    "ward_kana",
    "ward_roma",
    "kyoto_st",
    "kyoto_st_kana",
    "kyoto_st_roma",
    "oaza_cho",
    "oaza_cho_kana",
    "oaza_cho_roma",
    "chome",
    "chome_kana",
    "chome_number",
    "chome_roma",
    "koaza",
    "koaza_kana",
    "koaza_roma",
    "oaza_cho_dist",
    "koaza_dist",
    "rsdt_addr_code",
    "rsdt_addr_type_code",
    "oaza_cho_aka_flg",
    "koaza_aka_flg",
    "status_flg",
    "kiban_flg",
    "efct_date",
    "ablt_date",
    "oaza_cho_gj",
    "koaza_gj",
    "kyoto_st_gj",
    "rep_lon",
    "rep_lat",
]

# コードと文字図形名は原文のまま残す。起番の 0 と空欄は別の値。
CHECKS = {
    "lg_code": "regexp_full_match(lg_code, '[0-9]{6}') AND left(lg_code, 2) = pref_code AND pref_code BETWEEN '01' AND '47'",
    "machiaza_id": "regexp_full_match(machiaza_id, '[0-9]{7}')",
    "machiaza_type_code": "machiaza_type_code IN ('1','2','3','4','5','6')",
    "rsdt_addr_code": "rsdt_addr_code IN ('0','1','2')",
    "rsdt_addr_type_code": """(rsdt_addr_code = '0' AND rsdt_addr_type_code IS NULL)
        OR (rsdt_addr_code IN ('1','2') AND rsdt_addr_type_code IN ('1','2'))""",
    "oaza_cho_aka_flg": "oaza_cho_aka_flg IN ('0','1')",
    "koaza_aka_flg": "koaza_aka_flg IS NULL OR koaza_aka_flg IN ('0','1')",
    "status_flg": "status_flg IN ('0','1')",
    "kiban_flg": "kiban_flg IS NULL OR kiban_flg IN ('0','1')",
    "coordinates": """(rep_lon IS NULL AND rep_lat IS NULL) OR
        (rep_lon BETWEEN -180 AND 180 AND rep_lat BETWEEN -90 AND 90)""",
    "dates": "efct_date IS NULL OR ablt_date IS NULL OR efct_date <= ablt_date",
}


def load_towns(con, path: Path):
    with path.open(encoding="utf-8", newline="") as stream:
        if next(csv.reader(stream), None) != COLUMNS:
            raise ValueError("町字CSVのヘッダーが公表仕様の44列と一致しません")
    con.execute(
        """
        CREATE TEMP TABLE towns AS
        SELECT * REPLACE (
            rep_lon::DOUBLE AS rep_lon, rep_lat::DOUBLE AS rep_lat,
            efct_date::DATE AS efct_date, ablt_date::DATE AS ablt_date
        )
        FROM read_csv(?, header=true, all_varchar=true, delim=',', strict_mode=true)
    """,
        [str(path)],
    )
    checks = ", ".join(f"countif(({expr}) IS NOT TRUE)" for expr in CHECKS.values())
    errors = con.execute(f"SELECT {checks} FROM towns").fetchone()
    bad = {col: n for col, n in zip(CHECKS, errors) if n}
    if bad:
        raise ValueError(f"町字CSVの値が不正です: {bad}")
    rows, keys, prefs = con.execute(
        """
        SELECT count(*), count(DISTINCT (lg_code, machiaza_id)), count(DISTINCT pref_code)
        FROM towns
    """
    ).fetchone()
    if not rows or rows != keys:
        raise ValueError(f"町字CSVが空かキーが重複しています: {rows} 行、{keys} キー")
    return rows, prefs


def compare(con, old_csv: Path, sample: bool):
    # 旧版の住居表示と非実施の2行を同じ町字キーにまとめる。
    con.execute(
        """
        CREATE TEMP TABLE previous AS
        SELECT lg_code, machiaza_id,
            CASE WHEN count(DISTINCT rsdt_addr_flg) > 1 THEN '2' ELSE min(rsdt_addr_flg) END AS old_code
        FROM read_csv(?, header=true, all_varchar=true, delim=',')
        WHERE NOT ? OR lg_code IN (SELECT lg_code FROM towns)
        GROUP BY lg_code, machiaza_id
    """,
        [str(old_csv), sample],
    )
    result = con.execute(
        """
        SELECT coalesce(t.lg_code, p.lg_code) AS local_government_code,
            countif(p.lg_code IS NULL) AS added,
            countif(t.lg_code IS NULL) AS removed,
            countif(t.rsdt_addr_code <> p.old_code) AS changed_display,
            countif(t.rsdt_addr_code = '2') AS mixed,
            countif(t.ablt_date IS NOT NULL) AS with_abolition_date,
            countif(t.rep_lon IS NOT NULL) AS points,
            count(t.lg_code) AS rows_new
        FROM towns t FULL JOIN previous p USING (lg_code, machiaza_id)
        GROUP BY 1 ORDER BY 1
    """
    )
    columns = [c[0] for c in result.description]
    return [dict(zip(columns, row)) for row in result.fetchall()]


def inspect(source: Path, previous_zip: Path, output: Path, *, sample: bool):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp, duckdb.connect() as con:
        work = Path(tmp)
        csv_path = work / "mt_machiaza.csv"
        # SHA-256 と読み込みで同じ入力を使う。
        snapshot = work / "input"
        shutil.copyfile(source, snapshot)
        # 最後まで展開し、gzip の CRC と長さも検査する。
        opener = open if sample else gzip.open
        with opener(snapshot, "rb") as src, csv_path.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        rows, prefs = load_towns(con, csv_path)
        if not sample and prefs != 47:
            raise ValueError(f"全国版に47都道府県がそろっていません: {prefs}")
        with zipfile.ZipFile(previous_zip) as archive:
            old_csv = Path(archive.extract("mt_town_all.csv", work))
        differences = compare(con, old_csv, sample)
        with snapshot.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        target = "sample.parquet" if sample else "mt_machiaza.parquet"
        con.execute(
            """
            COPY (SELECT *, $digest AS source_sha256 FROM towns ORDER BY lg_code, machiaza_id)
            TO $dst (FORMAT parquet, COMPRESSION zstd)
        """,
            {"digest": digest, "dst": str(work / target)},
        )
        (work / target).replace(output / target)
        return {"rows": rows, "sha256": digest, "municipalities": differences}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="全国版の mt_machiaza.csv.gz")
    parser.add_argument(
        "--sample", action="store_true", help="非圧縮CSVで掲載市区町村のみを比較する"
    )
    args = parser.parse_args()
    report = inspect(
        args.source,
        Path("data/mt_town_all.csv.zip"),
        Path("data/abr/check"),
        sample=args.sample,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
