SELECT
    lg_code AS local_government_code,
    machiaza_id AS street_address_id,
    prc_id AS land_id,
    prc_num1 AS land_number_1,
    prc_num2 AS land_number_2,
    prc_num3 AS land_number_3,
    rsdt_addr_flg = '1' AS displayed_address_flag,
    rep_lon,
    rep_lat
FROM {{ ref('raw_mt_parcel') }}
