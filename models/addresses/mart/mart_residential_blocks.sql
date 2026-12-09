{{ config(materialized='table') }}

-- local_government_code で絞って読むときに Parquet の行グループを読み飛ばせるよう、キーの順に並べて書く
SELECT
    b.local_government_code,
    b.street_address_id,
    b.block_id,
    b.block_number,
    ST_Point(pos.rep_lon, pos.rep_lat) AS geometry
FROM {{ ref('stg_rsdtdsp_blk') }} b
LEFT JOIN {{ ref('stg_rsdtdsp_blk_pos') }} pos
    ON b.local_government_code = pos.local_government_code
    AND b.street_address_id = pos.street_address_id
    AND b.block_id = pos.block_id
ORDER BY b.local_government_code, b.street_address_id, b.block_id
