"""アドレス・ベース・レジストリ マスタデータパイプライン。

1. data/ の zip ファイルを展開し、取得したファイルの一覧（source_file）を書く
2. 位置参照・住居表示のマスタを都道府県ごとにダウンロードして展開し、地番のマスタを市区町村ごとに
   ダウンロードして使う列だけの Parquet にする
3. dbt ビルド

データ更新手順:
  都道府県・市区町村・町字のマスタは、ABR サイト (https://dataset.address-br.digital.go.jp/)
  から最新の zip をダウンロードし、data/ に配置してコミットする。git 履歴でデータバージョンを追跡できる。
  位置参照・住居表示のマスタは件数が大きいので git に入れず、ビルドのたびに取る。
  配信元は国外からの取得を 403 で拒むので（GitHub Actions のランナーは米国）、日本で取った
  zip の写しを assets.queria.io に置いてそこから取る。写しが無いか合わないときは配信元から取る。
  写しの作り直しは scripts/refresh_abr_mirror.py を日本から流し、ABR_MIRROR_DATE を書き換える。
"""

import csv
import hashlib
import json
import logging
import shutil
import zipfile
from pathlib import Path
from urllib.error import HTTPError

import duckdb
from dbt.cli.main import dbtRunner

from shared.fetch import download, fetch, replacing

logger = logging.getLogger("pipelines")

DATA_DIR = Path("data")
ABR_DIR = DATA_DIR / "abr"

ABR_BASE_URL = "https://data.address-br.digital.go.jp"
# 写しは日付ごとに別の場所に置き、同じ名前で上書きしない（CDN が古い中身を返し続けるため）
ABR_MIRROR_DATE = "20261101"
ABR_MIRROR_URL = f"https://assets.queria.io/abr/address-br-{ABR_MIRROR_DATE}"
USER_AGENT = "dataset-address-br (+https://github.com/queria-io/dataset-address-br)"

ZIPS = [
    "mt_pref_all",
    "mt_pref_pos_all",
    "mt_city_all",
    "mt_city_pos_all",
    "mt_town_all",
    "mt_town_fullset_all",
]

# data/ の zip の掲載ページ（ABR サイトの各データセットの説明）
PAGE_URLS = {
    "mt_pref_all": "https://dataset.address-br.digital.go.jp/documents/45bcb60e4dc747b58def5493ab829825/about",
    "mt_pref_pos_all": "https://dataset.address-br.digital.go.jp/documents/535e5c01f4af4f5bba72618472f07db9/about",
    "mt_city_all": "https://dataset.address-br.digital.go.jp/documents/5e130d8117c6426fa1f53a5dbf90cb74/about",
    "mt_city_pos_all": "https://dataset.address-br.digital.go.jp/documents/7108b74d9fad4e79997538ec40aa8015/about",
    "mt_town_all": "https://dataset.address-br.digital.go.jp/documents/b80e77a0e2d24e5692be4af885eb3de7/about",
    "mt_town_fullset_all": "https://dataset.address-br.digital.go.jp/documents/061100c569ac4ba49cd4a6cda21b5a8d/about",
}

# 取得したファイルの一覧。dbt の raw が読む
SOURCE_FILE_PATH = ABR_DIR / "source_file.parquet"

# 都道府県ごとに配信されるマスタ。data/abr/<名前>/<名前>_pref<NN>.csv に展開する
PREF_DATASETS = [
    "mt_town_pos",
    "mt_rsdtdsp_blk",
    "mt_rsdtdsp_blk_pos",
    "mt_rsdtdsp_rsdt",
    "mt_rsdtdsp_rsdt_pos",
]

PREF_CODES = [f"{code:02d}" for code in range(1, 48)]

# 市区町村ごとに配信されるマスタ。data/abr/<名前>/<名前>_city<lg_code>.parquet に、使う列だけ書く。
# 配信元に無い市区町村がある（政令市の市そのもの、地番の無い村、座標の付く筆が 1 つも無い市区町村）。
# 全国の CSV を展開すると約 32GB になり、Actions のランナーのディスクに収まらない。
# 市区町村ごとに展開してすぐ Parquet にし、CSV は消す
CITY_DATASETS = {
    "mt_parcel": ["lg_code", "machiaza_id", "prc_id", "prc_num1", "prc_num2", "prc_num3", "rsdt_addr_flg"],
    "mt_parcel_pos": ["lg_code", "machiaza_id", "prc_id", "rep_lon", "rep_lat"],
}

# 地番に代表点を付けた表を、市区町村ごとに置く。全国の約 2 億行を 1 回で結合するとランナーのメモリに
# 収まらないので、1 市区町村ずつ結合して並べ、addresses.parcels はファイル名（lg_code）の順に読むだけにする
PARCEL_DIR = ABR_DIR / "parcel"


def main():
    _extract_all()
    _write_source_files()
    manifest, missing = _load_mirror_manifest()
    _download_pref_all(manifest)
    _download_city_all(manifest, missing)
    _join_parcels_all()

    dbt = dbtRunner()

    result = dbt.invoke(["deps"])
    if not result.success:
        raise SystemExit("dbt deps failed")

    result = dbt.invoke(["run"])
    if not result.success:
        raise SystemExit("dbt run failed")

    result = dbt.invoke(["docs", "generate"])
    if not result.success:
        raise SystemExit("dbt docs generate failed")


def _extract_all() -> None:
    """data/ 内の zip ファイルを CSV に展開する。"""
    for filename in ZIPS:
        _extract(filename)


def _extract(filename: str) -> None:
    """zip を展開する。CSV が既に存在すればスキップ。"""
    csv_path = DATA_DIR / f"{filename}.csv"
    zip_path = DATA_DIR / f"{filename}.csv.zip"

    if csv_path.exists():
        logger.info(f"  skip (already exists: {csv_path})")
        return

    if not zip_path.exists():
        raise FileNotFoundError(f"{zip_path} not found. Download from ABR site.")

    logger.info(f"  extracting {zip_path.name}...")
    with zipfile.ZipFile(zip_path) as zf:
        zf.extract(f"{filename}.csv", DATA_DIR)


def _write_source_files() -> None:
    """data/ の zip を source_file の行にして SOURCE_FILE_PATH に書く。

    zip は ABR サイトから手で取得してコミットしたもので、取得した日時と応答のヘッダーは残っていないので NULL にする。
    paths はその zip から展開した CSV で、raw の各行の source_path と突き合わせる。
    """
    rows = [
        {
            "url": f"{ABR_BASE_URL}/{name.removesuffix('_all')}/{name}.csv.zip",
            "page_url": PAGE_URLS[name],
            "sha256": _sha256(DATA_DIR / f"{name}.csv.zip"),
            "bytes": (DATA_DIR / f"{name}.csv.zip").stat().st_size,
            "media_type": "application/zip",
            "paths": [str(DATA_DIR / f"{name}.csv")],
        }
        for name in ZIPS
    ]
    ABR_DIR.mkdir(parents=True, exist_ok=True)
    with replacing(SOURCE_FILE_PATH) as partial, duckdb.connect() as con:
        con.execute(
            """
            COPY (
                SELECT r.url, r.page_url, r.sha256, r.bytes, r.media_type,
                    NULL::VARCHAR AS retrieved_at, NULL::VARCHAR AS etag, NULL::VARCHAR AS last_modified, r.paths
                FROM (SELECT unnest($rows, recursive := true)) AS r
                ORDER BY r.url
            ) TO $dst (FORMAT parquet)
            """,
            {"rows": rows, "dst": str(partial)},
        )


def pref_zip_key(dataset: str, pref_code: str) -> str:
    """配信元と写しで共通の、zip の置き場所（ABR_BASE_URL / ABR_MIRROR_URL からの相対）。"""
    return f"{dataset}/pref/{dataset}_pref{pref_code}.csv.zip"


def city_zip_key(dataset: str, lg_code: str) -> str:
    """配信元と写しで共通の、市区町村ごとの zip の置き場所。"""
    return f"{dataset}/city/{dataset}_city{lg_code}.csv.zip"


def city_codes() -> list[str]:
    """市区町村マスタ（data/mt_city_all.csv）の lg_code。"""
    with (DATA_DIR / "mt_city_all.csv").open(encoding="utf-8") as f:
        return sorted({row["lg_code"] for row in csv.DictReader(f)})


def _load_mirror_manifest() -> tuple[dict[str, dict], set[str]]:
    """写しの目録（キーごとの bytes と sha256）と、配信元に無いと確かめたキー。
    取れなければ空で、すべて配信元から取る。"""
    try:
        body = fetch(f"{ABR_MIRROR_URL}/manifest.json", user_agent=USER_AGENT, not_found_ok=True)
        if body is None:
            logger.warning("  mirror manifest not found; downloading from the origin")
            return {}, set()
        manifest = json.loads(body)
        files = manifest["files"]
        if not isinstance(files, dict):
            raise TypeError(f"files is {type(files).__name__}, not an object")
        return files, set(manifest.get("missing", []))
    except Exception as error:
        logger.warning(f"  mirror manifest unavailable: {error}")
        return {}, set()


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _download_pref_all(manifest: dict[str, dict]) -> None:
    for dataset in PREF_DATASETS:
        for pref_code in PREF_CODES:
            _download_pref(dataset, pref_code, manifest)


def _download_city_all(manifest: dict[str, dict], missing: set[str]) -> None:
    codes = city_codes()
    for dataset in CITY_DATASETS:
        for lg_code in codes:
            _download_city(dataset, lg_code, manifest, missing)


def _download_zip(key: str, zip_path: Path, manifest: dict[str, dict]) -> None:
    """写しから取り、目録の sha256 と合えば使う。目録に無い・取れない・合わないときは配信元から取る。

    写しが再試行のあとも取れなければ、残りもすべて配信元から取る（1 件ごとに再試行を待たない）。
    """
    entry = manifest.get(key)
    if entry:
        try:
            download(f"{ABR_MIRROR_URL}/{key}", zip_path, user_agent=USER_AGENT)
            if _sha256(zip_path) == entry["sha256"]:
                return
            logger.warning(f"  mirror checksum mismatch: {key}")
        except Exception as error:
            logger.warning(f"  mirror download failed: {key} ({error}); downloading the rest from the origin")
            manifest.clear()
    download(f"{ABR_BASE_URL}/{key}", zip_path, user_agent=USER_AGENT)


def _download_pref(dataset: str, pref_code: str, manifest: dict[str, dict]) -> None:
    """都道府県1つ分の zip を取って CSV を展開する。CSV が既に存在すればスキップ。"""
    filename = f"{dataset}_pref{pref_code}.csv"
    out_dir = ABR_DIR / dataset
    csv_path = out_dir / filename

    if csv_path.exists():
        logger.info(f"  skip (already exists: {csv_path})")
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{filename}.zip"
    logger.info(f"  downloading {zip_path.name}...")
    _download_zip(pref_zip_key(dataset, pref_code), zip_path, manifest)

    # 展開が途中で切れても、書きかけの CSV を取得済みとして残さない
    with zipfile.ZipFile(zip_path) as zf, zf.open(filename) as src, replacing(csv_path) as partial:
        with partial.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    zip_path.unlink()


def _download_city(dataset: str, lg_code: str, manifest: dict[str, dict], missing: set[str]) -> None:
    """市区町村 1 つ分の zip を取り、使う列だけの Parquet にする。配信元に無い市区町村は飛ばす。"""
    key = city_zip_key(dataset, lg_code)
    filename = f"{dataset}_city{lg_code}.csv"
    out_dir = ABR_DIR / dataset
    csv_path = out_dir / filename
    parquet_path = out_dir / f"{dataset}_city{lg_code}.parquet"
    if parquet_path.exists() or key in missing:
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{filename}.zip"
    try:
        _download_zip(key, zip_path, manifest)
    except HTTPError as error:
        if error.code != 404:
            raise
        logger.info(f"  not published: {key}")
        return

    with zipfile.ZipFile(zip_path) as zf, zf.open(filename) as src, csv_path.open("wb") as dst:
        shutil.copyfileobj(src, dst)
    zip_path.unlink()
    _csv_to_parquet(csv_path, parquet_path, CITY_DATASETS[dataset])
    csv_path.unlink()


def _join_parcels_all() -> None:
    """地番マスタのある市区町村ごとに、代表点を付けた Parquet を data/abr/parcel/ に書く。既にあれば飛ばす。"""
    PARCEL_DIR.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as con:
        for parcel_path in sorted((ABR_DIR / "mt_parcel").glob("mt_parcel_city*.parquet")):
            lg_code = parcel_path.stem.removeprefix("mt_parcel_city")
            out_path = PARCEL_DIR / f"parcel_city{lg_code}.parquet"
            if not out_path.exists():
                pos_path = ABR_DIR / "mt_parcel_pos" / f"mt_parcel_pos_city{lg_code}.parquet"
                _join_parcels(con, parcel_path, pos_path, out_path)


def _join_parcels(con: duckdb.DuckDBPyConnection, parcel_path: Path, pos_path: Path, out_path: Path) -> None:
    """市区町村 1 つ分の地番に代表点を付け、町字・地番の順に並べて書く。

    同じ筆が同じ座標で 2 行入っていることがある（日野市で 18,385 行が 9,382 筆）ので、代表点は筆ごとに平均する。
    位置参照拡張が配信されない市区町村は、代表点を NULL にする
    """
    if pos_path.exists():
        pos = """
            SELECT lg_code, machiaza_id, prc_id, avg(lon) AS rep_lon, avg(lat) AS rep_lat
            FROM (
                SELECT lg_code, machiaza_id, prc_id,
                    try_cast(rep_lon AS DOUBLE) AS lon, try_cast(rep_lat AS DOUBLE) AS lat
                FROM read_parquet($pos)
            )
            WHERE lon IS NOT NULL AND lat IS NOT NULL
            GROUP BY lg_code, machiaza_id, prc_id
        """
        join = f"LEFT JOIN ({pos}) pos USING (lg_code, machiaza_id, prc_id)"
        coords = "pos.rep_lon, pos.rep_lat"
        params = {"pos": str(pos_path)}
    else:
        join, coords, params = "", "NULL::DOUBLE AS rep_lon, NULL::DOUBLE AS rep_lat", {}
    with replacing(out_path) as partial:
        con.execute(
            f"""
            COPY (
                SELECT p.lg_code, p.machiaza_id, p.prc_id, p.prc_num1, p.prc_num2, p.prc_num3,
                    p.rsdt_addr_flg, {coords}
                FROM read_parquet($parcel) p
                {join}
                WHERE p.lg_code IS NOT NULL
                ORDER BY p.lg_code, p.machiaza_id, p.prc_id
            ) TO $dst (FORMAT parquet, COMPRESSION zstd)
            """,
            {**params, "parcel": str(parcel_path), "dst": str(partial)},
        )


def _csv_to_parquet(csv_path: Path, parquet_path: Path, columns: list[str]) -> None:
    """CSV の columns の列だけを、文字列のまま Parquet に書く。型は raw のモデルで付ける。
    書きかけの Parquet を取得済みとして残さない"""
    select = ", ".join(f'"{c}"' for c in columns)
    with replacing(parquet_path) as partial, duckdb.connect() as con:
        con.execute(
            f"COPY (SELECT {select} FROM read_csv($src, header = true, all_varchar = true)) "
            "TO $dst (FORMAT parquet, COMPRESSION zstd)",
            {"src": str(csv_path), "dst": str(partial)},
        )


if __name__ == "__main__":
    main()
