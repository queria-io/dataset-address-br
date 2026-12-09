SELECT DISTINCT
    lg_code AS local_government_code,
    machiaza_id AS street_address_id,
    oaza_cho_uncmn_reg AS larger_section_town_registry_characters,
    oaza_cho_uncmn_mj AS larger_section_town_mj_characters,
    oaza_cho_uncmn_type AS larger_section_town_custom_character_type,
    oaza_cho_uncmn_code AS larger_section_town_custom_characters,
    koaza_uncmn_reg AS small_administrative_unit_registry_characters,
    koaza_uncmn_mj AS small_administrative_unit_mj_characters,
    koaza_uncmn_type AS small_administrative_unit_custom_character_type,
    koaza_uncmn_code AS small_administrative_unit_custom_characters,
    alias_oaza AS larger_section_town_alias,
    alias_oaza_kana AS larger_section_town_alias_kana,
    alias_oaza_roma AS larger_section_town_alias_en,
    alias_koaza AS small_administrative_unit_alias,
    alias_koaza_kana AS small_administrative_unit_alias_kana,
    alias_koaza_roma AS small_administrative_unit_alias_en
FROM {{ ref('raw_mt_town_fullset') }}
WHERE lg_code IS NOT NULL
