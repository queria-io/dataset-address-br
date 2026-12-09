-- 1つの住居に代表点が複数あることがある。平均を代表点にする
SELECT
    lg_code AS local_government_code,
    machiaza_id AS street_address_id,
    blk_id AS block_id,
    rsdt_id AS residence_id,
    rsdt2_id AS residence_branch_id,
    AVG(rep_lon) AS rep_lon,
    AVG(rep_lat) AS rep_lat
FROM {{ ref('raw_mt_rsdtdsp_rsdt_pos') }}
WHERE rep_lon IS NOT NULL AND rep_lat IS NOT NULL
GROUP BY lg_code, machiaza_id, blk_id, rsdt_id, rsdt2_id
