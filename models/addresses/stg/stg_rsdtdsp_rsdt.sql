SELECT
    lg_code AS local_government_code,
    machiaza_id AS street_address_id,
    blk_id AS block_id,
    rsdt_id AS residence_id,
    rsdt2_id AS residence_branch_id,
    blk_num AS block_number,
    rsdt_num AS residence_number,
    rsdt_num2 AS residence_branch_number
FROM {{ ref('raw_mt_rsdtdsp_rsdt') }}
WHERE lg_code IS NOT NULL
