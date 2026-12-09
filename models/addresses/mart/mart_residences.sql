{{ config(materialized='table') }}

-- local_government_code で絞って読むときに Parquet の行グループを読み飛ばせるよう、キーの順に並べて書く
SELECT
    r.local_government_code,
    r.street_address_id,
    r.block_id,
    r.residence_id,
    r.residence_branch_id,
    r.block_number,
    r.residence_number,
    r.residence_branch_number,
    ST_Point(pos.rep_lon, pos.rep_lat) AS geometry
FROM {{ ref('stg_rsdtdsp_rsdt') }} r
LEFT JOIN {{ ref('stg_rsdtdsp_rsdt_pos') }} pos
    ON r.local_government_code = pos.local_government_code
    AND r.street_address_id = pos.street_address_id
    AND r.block_id = pos.block_id
    AND r.residence_id = pos.residence_id
    AND r.residence_branch_id IS NOT DISTINCT FROM pos.residence_branch_id
ORDER BY r.local_government_code, r.street_address_id, r.block_id, r.residence_id, r.residence_branch_id
