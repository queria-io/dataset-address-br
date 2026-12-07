SELECT
    lg_code,
    LEFT(lg_code, 5) AS lg_code_5,
    LEFT(lg_code, 2) AS pref_code,
    pref AS pref_name,
    pref_kana AS pref_name_kana,
    pref_roma AS pref_name_roma,
    county AS county_name,
    county_roma AS county_name_roma,
    city AS city_name,
    city_kana AS city_name_kana,
    city_roma AS city_name_roma,
    ward AS ward_name,
    ward_kana AS ward_name_kana,
    ward_roma AS ward_name_roma,
    ward IS NOT NULL AS is_designated_city_ward,
    efct_date,
    source_path
FROM {{ ref('raw_mt_city') }}
WHERE lg_code IS NOT NULL
