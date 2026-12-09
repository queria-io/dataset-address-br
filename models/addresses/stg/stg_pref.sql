SELECT
    lg_code AS local_government_code,
    LEFT(lg_code, 2) AS prefecture_code,
    pref AS prefecture,
    pref_kana AS prefecture_kana,
    pref_roma AS prefecture_en,
    efct_date AS effective_date,
    source_path
FROM {{ ref('raw_mt_pref') }}
WHERE lg_code IS NOT NULL
