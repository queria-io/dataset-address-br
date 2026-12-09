SELECT
    lg_code AS local_government_code,
    LEFT(lg_code, 5) AS city_code,
    LEFT(lg_code, 2) AS prefecture_code,
    pref AS prefecture,
    pref_kana AS prefecture_kana,
    pref_roma AS prefecture_en,
    county,
    county_roma AS county_en,
    city,
    city_kana,
    city_roma AS city_en,
    ward,
    ward_kana,
    ward_roma AS ward_en,
    ward IS NOT NULL AS is_designated_city_ward,
    efct_date AS effective_date,
    source_path
FROM {{ ref('raw_mt_city') }}
WHERE lg_code IS NOT NULL
