-- 同じ町字の行が重なって配信されることがある（座標も同じ）
SELECT DISTINCT
    lg_code AS local_government_code,
    machiaza_id AS street_address_id,
    rep_lon,
    rep_lat
FROM {{ ref('raw_mt_town_pos') }}
WHERE rep_lon IS NOT NULL AND rep_lat IS NOT NULL
