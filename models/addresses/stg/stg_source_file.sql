{# 取得したファイルの記録を型付けする。paths はそのファイルから展開した CSV で、各テーブルの行の source_path と突き合わせる #}

select
    url,
    page_url,
    sha256,
    bytes,
    media_type,
    cast(retrieved_at as timestamptz) as retrieved_at,
    etag,
    last_modified,
    paths
from {{ ref('raw_source_file') }}
