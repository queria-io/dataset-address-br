SELECT
    lg_code AS local_government_code,
    machiaza_id AS street_address_id,
    blk_id AS block_id,
    blk_num AS block_number
FROM {{ ref('raw_mt_rsdtdsp_blk') }}
WHERE lg_code IS NOT NULL
