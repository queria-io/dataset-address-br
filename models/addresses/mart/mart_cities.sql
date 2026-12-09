{{ config(materialized='table') }}

SELECT
    c.* EXCLUDE (source_path),
    pos.geometry,
    sf.sha256 AS source_sha256
FROM {{ ref('stg_city') }} c
LEFT JOIN {{ ref('stg_city_pos') }} pos ON c.local_government_code = pos.local_government_code
LEFT JOIN {{ ref('stg_source_file') }} sf ON list_contains(sf.paths, c.source_path)
