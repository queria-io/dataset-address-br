SELECT
    lg_code AS local_government_code,
    ST_Point(rep_lon, rep_lat) AS geometry
FROM {{ ref('raw_mt_city_pos') }}
WHERE rep_lon IS NOT NULL AND rep_lat IS NOT NULL
