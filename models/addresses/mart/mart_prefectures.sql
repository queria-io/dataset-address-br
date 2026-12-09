{{ config(materialized='table') }}

SELECT
    p.* EXCLUDE (source_path),
    pos.geometry,
    sf.sha256 AS source_sha256
FROM {{ ref('stg_pref') }} p
LEFT JOIN {{ ref('stg_pref_pos') }} pos ON p.local_government_code = pos.local_government_code
LEFT JOIN {{ ref('stg_source_file') }} sf ON list_contains(sf.paths, p.source_path)
