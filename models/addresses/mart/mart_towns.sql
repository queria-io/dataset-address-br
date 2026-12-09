{{ config(materialized='table') }}

-- local_government_code で絞って読むときに Parquet の行グループを読み飛ばせるよう、キーの順に並べて書く
SELECT
    t.* EXCLUDE (source_path),
    f.* EXCLUDE (local_government_code, street_address_id),
    ST_Point(pos.rep_lon, pos.rep_lat) AS geometry,
    sf.sha256 AS source_sha256
FROM {{ ref('stg_town') }} t
LEFT JOIN {{ ref('stg_town_fullset') }} f
    ON t.local_government_code = f.local_government_code AND t.street_address_id = f.street_address_id
-- 位置参照拡張の住居表示フラグは町字マスタと食い違うことがあるので、結合には使わない
LEFT JOIN {{ ref('stg_town_pos') }} pos
    ON t.local_government_code = pos.local_government_code AND t.street_address_id = pos.street_address_id
LEFT JOIN {{ ref('stg_source_file') }} sf ON list_contains(sf.paths, t.source_path)
ORDER BY t.local_government_code, t.street_address_id
